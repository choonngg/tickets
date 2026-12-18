"""Local register-only Phase 6 experiment. All timestamps use the k6 host clock."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import statistics
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request

import compare as c
import phase6 as p

MGMT = 'http://127.0.0.1:18081/actuator/'
REPORT = c.HERE / 'results/queue_register_diagnosis.md'
COMMAND = 'cd backend/loadtest && ./queue/run-register-diagnosis.sh'
PORTS = (13306, 16379, 18080, 18081)


def management(path, token=''):
    req = urllib.request.Request(MGMT + path, headers={'Authorization': 'Bearer ' + token} if token else {})
    with c.HTTP.open(req, timeout=2) as response:
        return json.load(response)


def pool_sampler(token):
    def metric(name, tag=''):
        data = management('metrics/' + name + tag, token)
        return {m['statistic']: m['value'] for m in data['measurements']}

    busy = 'tomcat.threads.busy'
    tags = management('metrics/' + busy, token)['availableTags']
    connector, = [v for t in tags if t['tag'] == 'name' for v in t['values'] if '18080' in v]
    selector = '?' + urllib.parse.urlencode({'tag': 'name:' + connector})
    previous = metric('hikaricp.connections.acquire')

    def sample():
        nonlocal previous
        active = metric('hikaricp.connections.active')['VALUE']
        pending = metric('hikaricp.connections.pending')['VALUE']
        threads = metric(busy, selector)['VALUE']
        current = metric('hikaricp.connections.acquire')
        count = current['COUNT'] - previous['COUNT']
        elapsed = current['TOTAL_TIME'] - previous['TOTAL_TIME']
        previous = current
        return dict(active=active, pending=pending, busy=threads, acquire_count=count,
                    acquire_ms=1000 * elapsed / count if count else None,
                    acquire_timer_max_ms=current['MAX'] * 1000)
    return sample


def cpu_sampler(java, k6):
    ticks = os.sysconf('SC_CLK_TCK')
    def read():
        host = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
        data = dict(total=sum(host), idle=host[3] + host[4])
        for name, pid in [('JVM', java.pid), ('k6', k6.pid)]:
            fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
            data[name] = (int(fields[11]) + int(fields[12])) / ticks
        for name in ('mysql', 'redis'):
            usage = c.captured(c.COMPOSE + ['exec', '-T', name, 'cat', '/sys/fs/cgroup/cpu.stat'], timeout=4)
            data[name] = int(dict(line.split() for line in usage.splitlines())['usage_usec']) / 1e6
        return time.monotonic(), data
    last, previous = read()
    def sample():
        nonlocal last, previous
        now, current = read()
        delta = {k: v - previous[k] for k, v in current.items()}
        result = {k: 100 * delta[k] / (now - last) for k in ('JVM', 'k6', 'mysql', 'redis')}
        result['host'] = 100 * (1 - delta['idle'] / delta['total']) if delta['total'] else None
        last, previous = now, current
        return result
    return sample


def kernel():
    if shutil.which('nstat'):
        result = subprocess.run(['nstat', '-asz'], text=True, capture_output=True)
        return {f[0]: int(f[1]) for line in result.stdout.splitlines() if len(f := line.split()) >= 2
                and f[0] in ('TcpExtListenOverflows', 'TcpExtListenDrops', 'TcpExtTCPSynRetrans')}
    return {}


def recv_q():
    lines = c.captured(['ss', '-Hntl', 'sport = :18080'], timeout=2)
    return {'Recv-Q': max(int(line.split()[1]) for line in lines.splitlines())}


def collect(done, path, interval, sample):
    with path.open('w') as out:
        while not done.is_set():
            start = time.monotonic()
            try:
                row = sample()
            except Exception as exc:
                row = {'error': type(exc).__name__}
            print(json.dumps(dict(time=time.time(), **row)), file=out, flush=True)
            done.wait(max(0, interval - (time.monotonic() - start)))


def load(directory, app, tokens):
    pool = pool_sampler(tokens[1])
    inputs = directory / 'tokens.json'
    (directory / 'config.json').write_text('{}')
    done = threading.Event()
    before = kernel()
    try:
        inputs.write_text(json.dumps([tokens[i] for i in range(1, 2001)]))
        with (directory / 'k6.log').open('w') as log, ThreadPoolExecutor(3) as workers:
            args = ['k6', 'run', '--config', str(directory / 'config.json'), '--no-usage-report',
                    '-e', 'INPUT=' + str(inputs), '--out', 'json=' + str(directory / 'points.json'),
                    str(c.HERE / 'queue/register-diag.js')]
            k6 = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                  env={k: v for k, v in os.environ.items() if not k.startswith('K6_')})
            try:
                monitors = [('pool', .2, pool), ('cpu', 1, cpu_sampler(app, k6))]
                if shutil.which('ss'):
                    monitors.append(('socket', .2, recv_q))
                jobs = [workers.submit(collect, done, directory / (name + '.jsonl'), interval, func)
                        for name, interval, func in monitors]
                if k6.wait(timeout=130):
                    raise RuntimeError('k6 실행 실패 (k6.log)')
            finally:
                done.set()
                c.stop_app(k6)
            for job in jobs:
                job.result()
    finally:
        inputs.unlink(missing_ok=True)
    (directory / 'kernel.json').write_text(json.dumps([before, kernel()]))


def trial(directory, mode, jar, agent, env, anchor):
    directory.mkdir()
    c.sql('DROP DATABASE ticket_loadtest; CREATE DATABASE ticket_loadtest;')
    c.redis_reset()
    flags = ['--management.server.port=18081', '--management.server.address=127.0.0.1',
             '--server.tomcat.mbeanregistry.enabled=true', '--server.tomcat.accesslog.enabled=true',
             '--server.tomcat.accesslog.directory=' + str(directory), '--server.tomcat.accesslog.rotate=false',
             '--server.tomcat.accesslog.pattern=%{begin:msec}t %{us}T %U %{X-Diag-Key}i',
             '--ticket.queue.max-concurrent=1000', '--ticket.queue.admit-per-cycle=100']
    child = {k: v for k, v in os.environ.items() if not k.startswith(('SPRING_', 'TICKET_', 'MANAGEMENT_', 'SERVER_',
             'LOGGING_', 'JWT_', 'QUEUE_JWT_', 'GOOGLE_', 'AUTH_')) and k not in
             {'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JAVA_OPTIONS'}}
    with (directory / 'app.log').open('w') as log:
        app = subprocess.Popen(['java', '-Dloadtest.register=' + mode, '-javaagent:' + str(agent), '-Xms1g',
            '-Xmx1g', '-XX:ActiveProcessorCount=8', '-jar', str(jar), '--spring.profiles.active=prod',
            '--spring.config.additional-location=file:' + str(c.HERE / 'application-phase6.yaml'), *flags],
            env=dict(child, **env), stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 120
            while app.poll() is None and time.monotonic() < deadline:
                try:
                    if management('health')['status'] == 'UP':
                        break
                except OSError:
                    pass
                time.sleep(.5)
            else:
                raise RuntimeError('앱 시작 실패 (app.log)')
            c.seed(100, 100)
            c.warmup(c.access_tokens(env, 100))
            p.seed_dataset(anchor)
            load(directory, app, c.access_tokens(env, 2000))
        finally:
            c.stop_app(app)
    return summarize(directory, mode)


def fmt(value):
    return '미측정' if value is None else f'{value:.2f}'


def summarize(directory, mode):
    groups = defaultdict(list)
    requests = defaultdict(dict)
    opening = None
    invalid = 0
    with (directory / 'points.json').open() as points:
        for line in points:
            item = json.loads(line)
            if item['type'] != 'Point':
                continue
            metric, data = item['metric'], item['data']
            tags = data.get('tags', {})
            if metric == 'opening_epoch_ms':
                opening = data['value'] / 1000
            elif metric == 'invalid_body':
                invalid += data['value']
            elif 'key' in tags and metric.startswith('http_req_'):
                req = requests[tags['key']]
                req[metric[9:]] = data['value']
                if metric == 'http_req_duration':
                    req.update(api=tags['name'], wave=int(tags['wave']), code=int(tags['status']),
                               end=dt.datetime.fromisoformat(data['time'].replace('Z', '+00:00')).timestamp())
    if opening is None:
        raise ValueError('파도 시작 시각 누락')
    for file in directory.glob('access_log*'):
        for line in file.read_text().splitlines():
            start, us, path, key = line.split()
            if key in requests:
                requests[key]['server'] = float(us) / 1000
    first, codes = [], Counter()
    for req in requests.values():
        api, wave = req['api'], req['wave']
        codes[api, req['code']] += 1
        if api == 'register' and wave == 0:
            first.append(req)
        if 'server' in req:
            req['waiting − server'] = req['waiting'] - req['server']
        for metric in ('duration', 'blocked', 'connecting', 'tls_handshaking', 'sending', 'waiting', 'receiving',
                       'server', 'waiting − server'):
            if metric in req:
                for group in ('전체', wave):
                    groups[api + ' ' + metric, group].append(req[metric])
    segments = ('requireUser', 'concerts.findById', 'queue.register')
    for line in (directory / 'app.log').read_text().splitlines():
        if line.startswith('REGISTER_DIAG 1 '):
            user, *ns = map(int, line.split()[2:])
            for metric, value in zip(segments, ns):
                if value >= 0:
                    groups[metric, 0 if user <= 1000 else 10 if user <= 1500 else 30].append(value / 1e6)
    for file in directory.glob('*.jsonl'):
        for line in file.read_text().splitlines():
            sample = json.loads(line)
            age = sample.pop('time') - opening
            if 0 <= age < 45:
                for metric, value in sample.items():
                    if metric == 'error':
                        codes[file.stem + ' sample', value] += 1
                    elif value is not None:
                        groups[metric, 0 if age < 10 else 10 if age < 30 else 30].append(value)
                        groups[metric, '전체'].append(value)
    elapsed = max((r['end'] - opening for r in first), default=0)
    successes = sum(r['code'] == 200 for r in first)
    before, after = json.loads((directory / 'kernel.json').read_text())
    lines = [f'### {directory.name}', '',
             f'첫 파도 응답 {len(first)}/1000, 성공 {successes}, 예정 시작→마지막 응답 {elapsed:.3f}s, '
             f'성공 처리율 {fmt(successes / elapsed if elapsed > 0 else None)} req/s.',
             '', '응답 코드 및 샘플 오류 ' + ', '.join(f'{a} {b} × {n}' for (a,b),n in sorted(codes.items())),
             f'. 응답 본문 오류 {invalid:g}, 5xx {sum(n for (a,b),n in codes.items() if isinstance(b,int) and 500<=b<600)}.',
             '', '호스트 nstat 전후 차이 ' + ', '.join(k + ' ' + (str(after[k]-before[k]) if k in after and k in before
             else '미측정') for k in ('TcpExtListenOverflows','TcpExtListenDrops','TcpExtTCPSynRetrans')), '',
             '| 지표 | 구간 시작(s) | n | 평균 | p50 | p95 | p99 | 최대 |','|---|---:|---:|---:|---:|---:|---:|---:|']
    valid = True
    for wave, expected in [(0,1000),(10,500),(30,500)]:
        required = ['active','pending','busy','acquire_count','JVM','mysql','redis','k6','host']
        valid &= all(groups[m,wave] for m in required)
        for api in ('register','status'):
            successful = sum(r['api']==api and r['wave']==wave and r['code']==200 for r in requests.values())
            valid &= successful > 0 and len(groups[api+' server',wave]) >= successful
            if api == 'register':
                valid &= len(groups['register duration',wave]) == expected
                for m in segments:
                    count = len(groups[m,wave])
                    if mode == 'skip-db' and m != 'queue.register':
                        valid &= count == 0
                    else:
                        valid &= count >= successful
        groups.setdefault(('Recv-Q', wave), [])
    for (metric, wave), values in sorted(groups.items(), key=lambda x: (x[0][0], str(x[0][1]))):
        stats = [statistics.mean(values) if values else None, *(p.percentile(values,q) for q in (50,95,99)), max(values,default=None)]
        lines.append(f'| {metric} | {wave} | {len(values)} | ' + ' | '.join(map(fmt,stats)) + ' |')
    lines += ['', '필수 계측 표본 검사 ' + ('통과' if valid else '실패'), '']
    return lines, valid


def main(argv):
    argparse.ArgumentParser(prog='phase6.py register-diag', description='1000/100 등록 진단, 교차 순서 각 3회').parse_args(argv)
    os.umask(0o077)
    root = c.RAW / 'register-diag'
    root.mkdir(parents=True, exist_ok=True)
    anchor = dt.datetime.now(dt.timezone.utc)
    with (c.RAW / 'run.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run = Path(tempfile.mkdtemp(prefix=anchor.strftime('%Y%m%dT%H%M%SZ-'), dir=root))
        lines = ['# 대기열 등록 진단', '', 'skip-db는 측정 전용 변형, 운영 동작 아님.', '',
                 '재현 명령 `' + COMMAND + '`', '',
                 'max-concurrent 1000, admit-per-cycle 100, Hikari 10, Tomcat 200 / accept-count 100. '
                 '기존 queue 시드 및 워밍업. JVM 1 GiB, ActiveProcessorCount=8. '
                 '각 회차 baseline/skip-db 순서를 교대하며 등록과 status만 측정한다.', '',
                 '등록과 내부 호출은 도착 집단별, status는 요청 시작 시각별로 집계한다. '
                 '샘플 구간은 오픈 기준 [0,10), [10,30), [30,45)초. HTTP·내부 호출 단위는 ms. '
                 'waiting − server는 요청 ID로 짝지은 k6 waiting과 Tomcat 처리 시간 차이로 추정한 서버 앞 대기(ms). '
                 'blocked에는 연결 수립이 포함될 수 있다.', '',
                 '별도 관리 포트 18081에서 약 200ms마다 Hikari active/pending, 직전 샘플 이후 acquire 건수와 '
                 '건당 평균 ms와 타이머 MAX(ms), 18080 커넥터 busy를 읽는다. 샘플은 관측 종료 시각 기준. '
                 'Recv-Q는 18080 listen 소켓에서 accept를 기다리는 연결 수. '
                 'Linux cgroup v2 컨테이너와 프로세스 CPU는 한 코어=100%, host는 전체=100%로 약 1초마다 측정한다.', '',
                 f'UTC {anchor.isoformat()}, Linux {platform.release()}, 논리 CPU {os.cpu_count()}. '
                 f'원시 출력 `{run.relative_to(c.HERE)}`.','']
        owned = False
        completed = 0
        failure = None
        def interrupted(*_):
            raise KeyboardInterrupt()
        signal.signal(signal.SIGTERM, interrupted)
        try:
            version = c.captured(c.DOCKER + ['info','--format','{{.ServerVersion}}'])
            for port in PORTS:
                c.require_free_port(port)
            env = c.local_env()
            lines += [f'Docker {version}, {c.captured(["k6","version"])}. ' +
                      c.command(['java','-version'], capture_output=True).stderr.splitlines()[0], '']
            c.command(['./gradlew','--no-daemon','bootJar'], cwd=c.BACKEND)
            jar, = [x for x in (c.BACKEND / 'build/libs').glob('*.jar') if not x.name.endswith('-plain.jar')]
            agent = p.build_agent(run, 'RegisterTimer')
            owned = True
            c.command(c.COMPOSE + ['up','-d','--wait','--wait-timeout','240'])
            for repeat in (1,2,3):
                order = ('skip-db','baseline') if repeat == 2 else ('baseline','skip-db')
                for mode in order:
                    section, valid = trial(run / f'{repeat}-{mode}', mode, jar, agent, env, anchor)
                    lines.extend(section)
                    completed += 1
                    REPORT.write_text('\n'.join(lines))
                    if not valid:
                        raise RuntimeError('필수 계측 누락 (표본 검사 참조)')
        except (Exception, KeyboardInterrupt) as error:
            failure = (error.stderr or str(error)).strip() if isinstance(error, subprocess.CalledProcessError) else str(error) or type(error).__name__
        finally:
            if owned and subprocess.run(c.COMPOSE + ['down','--volumes','--remove-orphans']).returncode:
                failure = (failure or '') + ' 측정 compose 정리 실패'
            if failure:
                lines += [('실측 미실행' if not completed else f'완료 표 {completed}/6') + ' — ' + failure, '']
            REPORT.write_text('\n'.join(lines))
        if failure:
            raise SystemExit(failure)
