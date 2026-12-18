import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { SharedArray } from 'k6/data';
import { Gauge, Counter } from 'k6/metrics';

const users = new SharedArray('users', () => JSON.parse(open(__ENV.INPUT)));
const epoch = new Gauge('opening_epoch_ms');
const invalid = new Counter('invalid_body');
export const options = {
  scenarios: { opening: { executor: 'per-vu-iterations', vus: users.length, iterations: 1, maxDuration: '90s' } },
};
export function setup() { return Date.now() + 5000; }
export default function (start) {
  const id = exec.vu.idInTest;
  const wave = id <= 1000 ? 0 : id <= 1500 ? 10 : 30;
  if (id === 1) epoch.add(start);
  sleep(Math.max(0, start + wave * 1000 - Date.now()) / 1000);
  let seq = 0;
  function request(name) {
    const key = id + '-' + seq++;
    const age = (Date.now() - start) / 1000;
    const tags = { name, key, wave: String(name === 'register' ? wave : age < 10 ? 0 : age < 30 ? 10 : 30) };
    const headers = { Authorization: 'Bearer ' + users[id - 1], 'X-Diag-Key': key };
    return http.request(name === 'register' ? 'POST' : 'GET',
      'http://127.0.0.1:18080/api/queue/1' + (name === 'register' ? '' : '/status'),
      null, { headers, tags, timeout: '10s' });
  }
  if (request('register').status !== 200) return;
  while (Date.now() < start + 45000) {
    const res = request('status');
    if (res.status !== 200) return;
    try {
      const state = res.json();
      if (state.status === 'ADMITTED') return;
      if (state.status !== 'WAITING' || !(state.nextPollAfterMs > 0)) throw Error();
      sleep(Math.max(0, Math.min(state.nextPollAfterMs, start + 45000 - Date.now())) / 1000);
    } catch (_) { invalid.add(1); return; }
  }
}
