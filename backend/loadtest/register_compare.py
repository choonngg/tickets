"""Interleaved Phase 6 queue runs comparing the register cache and Hikari pool."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
from statistics import mean, median
import subprocess
import tempfile

import phase6 as p
from phase6 import c

VARIANTS = {'before': ('before', 10), 'after': ('after', 10), 'before-pool50': ('before', 50),
            'after1': ('after1', 10), 'after2': ('after2', 10)}
DEFAULT_ORDER = ('before', 'after', 'before-pool50')
AFTER1_JAR = c.RAW / 'jars/after1-cache.jar'  # prebuilt: cache only, register still checks the user
PAIR = (1000, 100)
REPORT = p.HERE / 'results/queue_register_compare.md'


def schedule(order, repeats):
    for i in range(repeats):
        offset = i % len(order)
        for name in order[offset:] + order[:offset]:
            yield i + 1, name


def prepare_jars(directory, versions, refs):
    jars = {}
    with tempfile.TemporaryDirectory() as tmp:
        for version in versions:
            source = c.BACKEND
            if version == 'after1':
                jars[version] = directory / 'after1.jar'
                shutil.copyfile(AFTER1_JAR, jars[version])
                continue
            if version == 'before':
                archive = Path(tmp) / 'before.tar'
                c.command(['git', 'archive', '-o', archive, refs[version], 'backend'], cwd=c.BACKEND.parent)
                c.command(['tar', '-xf', archive, '-C', tmp])
                source = Path(tmp) / 'backend'
            c.command(['bash', 'gradlew', '--no-daemon', 'bootJar'], cwd=source)
            jar, = [j for j in (source / 'build/libs').glob('*.jar') if not j.name.endswith('-plain.jar')]
            jars[version] = directory / (version + '.jar')
            shutil.copyfile(jar, jars[version])
    return jars


def first_wave(path):
    # k6 emits the HTTP timing points for each request together, with one timestamp.
    requests = []
    duration = None
    with path.open() as stream:
        for line in stream:
            if '"register"' not in line:
                continue
            point = json.loads(line)
            data = point['data']
            if point['type'] != 'Point' or data['tags'].get('name') != 'register':
                continue
            if point['metric'] == 'http_req_duration':
                if duration is not None:
                    raise ValueError('missing register blocked point')
                duration = data
            elif point['metric'] == 'http_req_blocked':
                if duration is None or duration['time'] != data['time']:
                    raise ValueError('unmatched register duration/blocked points')
                end = datetime.fromisoformat(data['time'].replace('Z', '+00:00')).timestamp()
                requests.append((end - (duration['value'] + data['value']) / 1000, duration['value']))
                duration = None
    if not requests or duration is not None:
        raise ValueError('incomplete register timing data')
    cutoff = min(start for start, _ in requests) + 5
    values = [ms for start, ms in requests if start < cutoff]
    return len(values), p.percentile(values, 95)


def metrics(result, wave):
    apis = result['apis']
    return {'register p95': apis['register']['p95'], 'register p99': apis['register']['p99'],
            '첫 파도 p95': wave, **{n + ' p95': apis.get(n, {}).get('p95') for n in ('status','enter','seat','purchase')},
            '5xx': sum(a['5xx'] for a in apis.values()),
            '비409 오류': sum(a['non409_errors'] for a in apis.values()),
            'active 최대': result['hikari_active_max'], 'pending 최대': result['hikari_pending_max']}


def report(directory, env, definitions, order, repeats, rows, target):
    cols = list(rows[0][2])
    lines = ['# 대기열 등록 비교', '', f'환경 {env}', f'원시 출력 {directory.relative_to(p.HERE)}', '',
             'queue.js 전체 흐름 · 1000/100 · 0/10/30초에 1000/500/500명 · Phase 6 공통 시드와 예열 · '
             'WorkerTimer · Tomcat 200/100 · JVM -Xms1g -Xmx1g -XX:ActiveProcessorCount=8 · Hikari 1초 간격', '',
             '변형 | git ref | SHA256 | Hikari max/min', '---|---|---|---']
    lines.extend(f'{n} | {ref} | {sha} | {pool}/{pool}' for n, (ref, sha, pool) in definitions.items())
    lines += ['', '지연 단위는 ms. 첫 파도는 최초 register 시작부터 5초 미만이며 시작은 완료 시각에서 duration과 blocked를 뺀 값이다.', '']

    def table(headers):
        lines.extend([' | '.join(headers), ' | '.join(['---'] * len(headers))])

    def cells(values):
        return ' | '.join('—' if v is None else f'{v:.2f}' for v in values)

    table(['순번', '회차', '변형', *cols, '첫 파도 건수', '유효', 'audit'])
    for seq, (r, n, values, count, valid, audit) in enumerate(rows, 1):
        lines.append(f'{seq} | {r} | {n} | {cells(values.values())} | {count} | {valid} | {json.dumps(audit)}')
    lines += ['', '회차 요약 및 before 대비 변화율 (%) · (변형 / before − 1) × 100 · 기준값 0 또는 유효 회차 부족 시 —', '']
    table(['통계', '변형', *cols])
    for label, fn in [('평균', mean), ('중앙값', median)]:
        summaries = {}
        for n in order:
            group = [row[2] for row in rows if row[1] == n and row[4]]
            summaries[n] = [fn(v[k] for v in group) if len(group) == repeats and all(v[k] is not None for v in group)
                            else None for k in cols]
            lines.append(f'{label} | {n} | {cells(summaries[n])}')
        if 'before' in summaries:
            for n in order:
                if n != 'before':
                    delta = [(v/b-1)*100 if b and v is not None else None for v, b in zip(summaries[n], summaries['before'])]
                    lines.append(f'{label} 변화율 (%) | {n} | {cells(delta)}')
    lines += ['', '저장소 루트에서 재현', '', f'`backend/loadtest/queue/run-register-compare.sh --repeats {repeats} --order {",".join(order)}`', '']
    saved = directory / target.name
    saved.write_text('\n'.join(lines))
    staged = target.with_suffix('.md.tmp')
    shutil.copyfile(saved, staged)
    staged.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--order', '--variants', default=','.join(DEFAULT_ORDER), help='comma-separated subset in first-round order')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--report', type=Path, default=REPORT, help='result document; an existing file is never overwritten')
    parser.add_argument('--dry-run', action='store_true', help='resolve refs and print the plan without building or measuring')
    args = parser.parse_args()
    order = args.order.split(',')
    if args.repeats < 1 or len(set(order)) != len(order) or set(order) - VARIANTS.keys():
        parser.error('choose distinct variants from ' + ','.join(VARIANTS) + ' and positive --repeats')
    target = args.report.resolve()
    if target.exists() and not args.dry_run:
        parser.error(f'{target} already exists; choose a new --report path')
    refs = {v: c.captured(['git', 'rev-parse', ref], cwd=c.BACKEND) for v, ref in [('before','e45dce0'),('after','HEAD')]}
    refs['after1'] = refs['after2'] = refs['after']
    for repeat, n in schedule(order, args.repeats):
        version, pool = VARIANTS[n]
        print(f'{repeat} {n}: {version}.jar {refs[version]} pool={pool} queue={PAIR}', flush=True)
    if args.dry_run:
        return
    p.RAW.mkdir(parents=True, exist_ok=True)
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    with (c.RAW / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            docker = c.captured(c.DOCKER + ['info', '--format', '{{.ServerVersion}}'])
        except subprocess.CalledProcessError as error:
            raise SystemExit('실측 미실행 — ' + error.stderr.strip()) from None
        for port in (13306, 16379, 18080):
            c.require_free_port(port)
        anchor = datetime.now(timezone.utc)
        directory = Path(tempfile.mkdtemp(prefix=anchor.strftime('compare-%Y%m%dT%H%M%SZ-'), dir=p.RAW))
        env = c.local_env()
        environment = dict(UTC=anchor.isoformat(), kernel=platform.release(), cpu=os.cpu_count(), docker=docker,
                           memory=Path('/proc/meminfo').read_text().splitlines()[0], k6=c.captured(['k6','version']),
                           java=c.command(['java','-version'], stderr=subprocess.PIPE).stderr.splitlines()[0])
        jars = prepare_jars(directory, sorted({VARIANTS[n][0] for n in order}), refs)
        hashes = {v: hashlib.sha256(j.read_bytes()).hexdigest() for v, j in jars.items()}
        definitions = {}
        for name in order:
            version, pool = VARIANTS[name]
            ref = refs[version] + {'after': ' + 작업 트리', 'after1': ' + 작업 트리(개선 1 보관 jar)',
                                   'after2': ' + 작업 트리(개선 2)'}.get(version, '')
            definitions[name] = (ref, hashes[version], pool)
        agent = p.build_agent(directory)
        rows = []
        try:
            c.command(c.COMPOSE + ['up', '-d', '--wait', '--wait-timeout', '240'])
            for repeat, n in schedule(order, args.repeats):
                version, pool = VARIANTS[n]
                dest = directory / f'{repeat}-{n}'
                print(f'측정 {dest.name}', flush=True)
                result = p.measure('queue', PAIR, repeat, env, jars[version], agent, anchor,
                                   directory=dest, pool_size=pool)
                count, wave = first_wave(dest / 'flow/k6.json')
                rows.append((repeat, n, metrics(result, wave), count, result['valid'], result['audit']))
        finally:
            c.command(c.COMPOSE + ['down', '--volumes', '--remove-orphans'])
        report(directory, environment, definitions, order, args.repeats, rows, target)
        if not all(row[4] for row in rows):
            raise SystemExit('유효성 실패 회차 있음. 결과표 참조.')


if __name__ == '__main__':
    main()
