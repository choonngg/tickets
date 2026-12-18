#!/usr/bin/env python3
"""Offline checks: synthetic results stay in temp files; never write measured reports."""
import copy
import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import phase6 as p
import register_diag as diag
import register_compare as compare


def check_compare(directory):
    order = list(compare.DEFAULT_ORDER)
    assert list(compare.schedule(order, 3)) == [
        (1, 'before'), (1, 'after'), (1, 'before-pool50'),
        (2, 'after'), (2, 'before-pool50'), (2, 'before'),
        (3, 'before-pool50'), (3, 'before'), (3, 'after')]
    assert {k: compare.VARIANTS[k] for k in order} == {'before': ('before', 10), 'after': ('after', 10), 'before-pool50': ('before', 50)}
    assert compare.VARIANTS['after1'] == ('after1', 10) and compare.VARIANTS['after2'] == ('after2', 10)
    assert [(i, n) for i, n in compare.schedule(['before', 'after1', 'after2'], 3)][3:6] == [(2, 'after1'), (2, 'after2'), (2, 'before')]
    common = []
    for name, (jar, pool) in ((n, compare.VARIANTS[n]) for n in order):
        with patch.object(p.c, 'sql'), patch.object(p.c, 'redis_reset'), patch.object(p.c, 'require_free_port'), \
             patch.object(p.subprocess, 'Popen', side_effect=InterruptedError) as launch:
            try:
                p.measure('queue', compare.PAIR, 1, {}, jar, 'WorkerTimer', None,
                          directory=directory / name, pool_size=pool)
            except InterruptedError:
                pass
            args = list(launch.call_args.args[0])
            assert args.pop(args.index('-jar') + 1) == jar
            for prop in ('maximum-pool-size', 'minimum-idle'):
                args.remove(f'--spring.datasource.hikari.{prop}={pool}')
            common.append((args, launch.call_args.kwargs['env']))
    assert common[0] == common[1] == common[2]
    assert '--ticket.queue.max-concurrent=1000' in common[0][0] and '--ticket.queue.admit-per-cycle=100' in common[0][0]
    path = directory / 'wave.json'
    with path.open('w') as stream:
        for second, duration, blocked in [(1, 1000, 0), (6, 1000, 1), (6, 500, 500)]:
            for metric, value in [('duration', duration), ('blocked', blocked)]:
                point = {'type': 'Point', 'metric': 'http_req_' + metric, 'data': {'tags': {'name': 'register'},
                         'value': value, 'time': f'2026-01-01T00:00:0{second}Z'}}
                print(json.dumps(point), file=stream)
    assert compare.first_wave(path) == (2, 1000)
    trial = [(1, name, {'register p95': value}, 2, True, {}) for name, value in zip(order, [100, 75, 110])]
    raw = directory / 'raw'
    raw.mkdir()
    target = directory / 'compare.md'
    with patch.object(compare, 'REPORT', target), patch.object(p, 'HERE', directory):
        compare.report(raw, {}, {n: ('ref', 'sha', 10) for n in order}, order, 1, trial, target)
    assert '평균 변화율 (%) | after | -25.00' in target.read_text()
    assert '중앙값 변화율 (%) | before-pool50 | 10.00' in target.read_text()


def check_register(directory):
    work = directory / 'diagnosis'
    work.mkdir()
    agent = p.build_agent(work, 'RegisterTimer')
    source = work / 'QueueService.java'
    source.write_text("""package com.project.ticket.domain.queue.service;
public class QueueService {
    int users, concerts;
    void requireUser(long user) { users++; }
    long findById(long id) { concerts++; return id; }
    static class Redis {
        long status(long id, long user) { return 0; }
        long register(long id, long user) { return 42; }
    }
    Redis redis = new Redis();
    long status(long id, long user) { return redis.status(id, user); }
    long register(long id, long user) {
        requireUser(user);
        if (findById(id) < 1) throw new IllegalArgumentException();
        return redis.register(id, user);
    }
    public static void main(String[] args) {
        var service = new QueueService();
        System.out.println(service.register(1, 2) + " " + service.users + " " + service.concerts);
    }
}
""")
    p.c.command(['javac', '-d', str(work), str(source)])
    for mode in (None, 'baseline', 'skip-db'):
        flags = ['-Dloadtest.register=' + mode] if mode else []
        output = p.c.captured(['java', *flags, '-javaagent:' + str(agent), '-cp', str(work),
                               'com.project.ticket.domain.queue.service.QueueService']).splitlines()
        assert output[-1] == ('42 0 0' if mode == 'skip-db' else '42 1 1'), output
        assert len(output) == (2 if mode else 1)
        if mode:
            prefix, concert, user, *times = output[0].split()
            assert (prefix, concert, user) == ('REGISTER_DIAG', '1', '2')
            assert [int(x) >= 0 for x in times] == [mode == 'baseline', mode == 'baseline', True]
    points = [{'metric': 'opening_epoch_ms', 'data': {'value': 1000}}]
    for metric, value in [('duration', 100), ('waiting', 90)]:
        points.append({'metric': 'http_req_' + metric, 'data': {'value': value, 'time': '1970-01-01T00:00:02Z',
                       'tags': {'name': 'register', 'key': '1-0', 'status': '200', 'wave': '0'}}})
    (work / 'points.json').write_text('\n'.join(json.dumps(dict(type='Point', **v)) for v in points))
    (work / 'access_log.log').write_text('1500 60000 /api/queue/1 1-0\n')
    (work / 'app.log').write_text('REGISTER_DIAG 1 1 100 200 300')
    (work / 'kernel.json').write_text('[{},{}]')
    rows, valid = diag.summarize(work, 'baseline')
    assert not valid and any('| register waiting − server | 0 | 1 | 30.00 |' in r for r in rows)


def main():
    nodes = p.explain_nodes('-> Sort (actual time=1.0..2.0 rows=3 loops=1)\\n    -> Index lookup on seat using ix (cost=4 rows=5) (actual time=0.01..0.02 rows=5 loops=3)')
    assert nodes[1]['rows_total'] == 15 and nodes[0]['rows_total'] == 3
    assert 'Index lookup' in nodes[1]['path']
    try:
        p.explain_nodes('never executed')
        raise AssertionError('missing actual output accepted')
    except ValueError:
        pass
    assert p.percentile([10, 20, 30], 95) == 29
    pair = (1000, 100)
    row = {'valid': True, 'max_concurrent': 1000, 'admit_per_cycle': 100, 'occupancy_max': 900,
           'apis': {'purchase': {'p95': 1000, 'p99': 2000, '5xx': 0, 'non409_error_rate': 0.00099}}}
    assert p.queue_pass(row)
    assert p.recommend([row, row, row], [pair], 3) == pair
    assert p.recommend([row], [pair], 3) is None
    for key, value in [('p95', 1001), ('p99', 2001), ('5xx', 1), ('non409_error_rate', 0.001)]:
        failed = copy.deepcopy(row)
        failed['apis']['purchase'][key] = value
        assert not p.queue_pass(failed)
        assert p.recommend([row, row, failed], [pair], 3) is None
    high_failed = dict(row, max_concurrent=2000, valid=False)
    assert p.recommend([row]*3 + [high_failed]*3, [pair, (2000, 100)], 3) == pair
    failed = dict(row, occupancy_max=799)
    assert not p.queue_pass(failed)
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        check_compare(directory)
        check_register(directory)
        raw = directory / 'points.json'
        def point(user, status, seconds):
            return json.dumps({'type': 'Point', 'metric': 'api_responses', 'data': {
                'value': 1, 'time': f'2026-01-01T00:00:{seconds:02d}Z',
                'tags': {'api': 'purchase', 'status': str(status), 'user': str(user)}}})
        raw.write_text('\n'.join([point(1, 201, 1), point(2, 409, 2), point(3, 500, 3), point(4, 0, 4)]))
        codes, outcomes, times = p.parse_points(raw)
        summary = {'metrics': {'purchase_duration': {'values': {'min': 100, 'p(95)': 150, 'p(99)': 200}}}}
        stats = p.api_stats(summary, codes, times, 'purchase')['purchase']
        assert stats['5xx'] == 1 and stats['non409_errors'] == 2 and stats['non409_error_rate'] == 0.5
        assert abs(stats['tps'] - 4/3.1) < 1e-8 and outcomes[2] == 409
        raw.write_text(point(1, 201, 1) + '\n' + point(1, 201, 2))
        try:
            p.parse_points(raw)
            raise AssertionError('duplicate accepted')
        except ValueError:
            pass
        with patch.object(p.c, 'sql') as sql, patch.object(p.c, 'redis_reset'):
            anchor = datetime.datetime(2026, 10, 8, tzinfo=datetime.timezone.utc)
            p.seed_dataset(anchor)
            first = sql.call_args.args[0]
            p.seed_dataset(anchor)
            assert first == sql.call_args.args[0]
            assert first.count('INSERT INTO seat(') == 300
            assert first.count('INSERT INTO ticket(') == 38
            assert "(300000,20,'J',50,30,10000,'AVAILABLE')" in first
            assert "(15001,2,'A',1,1,10000,'SOLD')" in first
        # Actual JVM transformation: normal return, caught exception, early return,
        # implicit uncaught exception must all emit exactly one elapsed-time record.
        agent = p.build_agent(directory)
        source = directory / 'com/project/ticket/domain/queue/service/QueueAdmissionWorker.java'
        source.parent.mkdir(parents=True)
        source.write_text('''package com.project.ticket.domain.queue.service;
public class QueueAdmissionWorker {
  static int mode;
  public void runCycle() {
    if (mode == 1) return;
    if (mode == 2) { Object o=null; o.toString(); }
    try { if (mode == 3) throw new RuntimeException(); Thread.sleep(20); }
    catch (Exception e) { return; }
  }
  public static void main(String[] args) {
    for (mode=0; mode<4; mode++) try { new QueueAdmissionWorker().runCycle(); } catch (Exception e) {}
  }
}''')
        p.c.command(['javac', '-d', str(directory), str(source)])
        output = p.c.captured(['java', '-javaagent:' + str(agent), '-cp', str(directory),
                               'com.project.ticket.domain.queue.service.QueueAdmissionWorker'])
        logfile = directory / 'app.log'
        logfile.write_text(output)
        samples = p.worker_samples(logfile, 0, 1e12)
        assert len(samples) == 4, output
        assert samples[0]['duration_ms'] >= 15
        assert p.worker_samples(logfile, 0, 1) == []
        # k6 inspect parses/imports each complete script without network or Docker.
        inputs = directory / 'input.json'
        inputs.write_text(json.dumps([{'id': 1, 'at': 'synthetic', 'entry': 'synthetic', 'arrivalMs': 0}]))
        env = {k: v for k, v in os.environ.items() if not k.startswith('K6_')}
        for script, mode in [('queue/register-diag.js', 'register-diag'), ('queue/queue.js', 'queue'), ('index/index.js', 'reads'), ('index/index.js', 'purchase')]:
            p.c.captured(['k6', 'inspect', '-e', 'INPUT=' + str(inputs), '-e', 'MODE=' + mode,
                          str(p.HERE / script)], env=env)
        (directory / 'results').mkdir()
        for kind, conditions in [('queue', p.PAIRS), ('index', list(p.CANDIDATES))]:
            with patch.object(p, 'HERE', directory):
                p.report(kind, [], {'synthetic': True}, conditions, 3, 'synthetic blocked')
            name = 'queue_numbers.md' if kind == 'queue' else 'index_comparison.md'
            text = (directory / 'results' / name).read_text()
            assert '실측 미실행' in text
            assert ('추천 보류' if kind == 'queue' else '채택 보류') in text
            assert '미측정' in text and '운영 재측정 권장' in text
        # Completed report paths and candidate isolation checks, with synthetic
        # data confined to temporary report files.
        sample_api = dict(stats, **{'5xx': 0, 'non409_errors': 0, 'non409_error_rate': 0, 'p95': 100, 'p99': 200, 'success_tps': 300})
        sample = dict(row, repeat=1, apis={n: sample_api for n in ['register', 'status', 'enter', 'seat', 'purchase']},
                      hikari_active_max=10, hikari_pending_max=0, hikari_acquire_mean_ms=1,
                      audit={'tickets': 4000}, worker_p95_ms=2, worker_max_ms=3,
                      arrival={'p(95)': 2}, active_residence={'p(95)': 80000})
        with patch.object(p, 'HERE', directory):
            p.report('queue', [sample], {}, [pair], 1)
        assert '추천: max-concurrent=1000' in (directory / 'results/queue_numbers.md').read_text()
        index_rows = []
        for candidate in p.CANDIDATES:
            index_rows.append(dict(sample, candidate=candidate,
                apis={n: sample_api for n in ['seat', 'ticket', 'concert', 'purchase']},
                plans={'sections': [nodes, nodes, nodes]}, sizes='seat\tPRIMARY\t16384',
                reads={'hikari_active_max': 10, 'hikari_pending_max': 0, 'hikari_acquire_mean_ms': 1, 'valid': True}))
        with patch.object(p, 'HERE', directory):
            p.report('index', index_rows, {}, list(p.CANDIDATES), 1)
        assert '구매 201 TPS 300.00' in (directory / 'results/index_comparison.md').read_text()
        with patch.object(p.c, 'sql', return_value='seat\t1\tix_seat_concert_status\t1\tconcert_id'):
            try:
                p.snapshots(directory, 'baseline')
                raise AssertionError('contaminated baseline accepted')
            except RuntimeError:
                pass
        # Even subprocess failure removes the signed input and saves monitor errors.
        with patch.object(p.c, 'metric', return_value={'COUNT': 1, 'TOTAL_TIME': 0, 'VALUE': 0}), \
             patch.object(p.subprocess, 'run', side_effect=RuntimeError('synthetic failure')):
            try:
                p.run_k6(directory / 'failed-run', p.HERE / 'queue/queue.js', [{'at': 'synthetic'}], 'synthetic', 'queue')
                raise AssertionError('failure ignored')
            except RuntimeError:
                pass
        assert not (directory / 'failed-run/input.json').exists()
        for wrapper in ['queue/run-register-diagnosis.sh', 'queue/run-queue-numbers.sh', 'index/run-index-comparison.sh']:
            p.c.command(['bash', '-n', str(p.HERE / wrapper)])
    print('Phase 6 offline checks passed: seed/parser/SLO/recommendation/agent/k6/shell/report')


if __name__ == '__main__':
    main()
