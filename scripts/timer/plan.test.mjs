// node --test scripts/timer/  — the timer's decisions against a fake GitHub.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { dailyDue, tick } from './plan.mjs';

const at = (iso) => new Date(iso);
const run = (created_at, extra = {}) => ({ created_at, status: 'completed', event: 'schedule', ...extra });

// A fake GitHub: runs per workflow file, and a log of dispatches.
function fakeGitHub(runs = {}) {
  const dispatched = [];
  const gh = async (path, opts = {}) => {
    const m = path.match(/workflows\/([^/]+)\/(runs|dispatches)/);
    const wf = m[1];
    if (m[2] === 'dispatches') {
      assert.equal(opts.method, 'POST');
      assert.deepEqual(opts.body, { ref: 'main' });
      dispatched.push(wf);
      return { status: 204, json: {} };
    }
    const since = decodeURIComponent((path.match(/created=([^&]+)/) || [])[1] || '').replace('>=', '');
    const list = (runs[wf] || []).filter((r) => !since || r.created_at >= since);
    return { status: 200, json: { workflow_runs: list } };
  };
  return { gh, dispatched };
}

test('a slot starts once, after its time and within the window', () => {
  const runs = [run('2026-12-08T06:31:00Z', { event: 'workflow_dispatch' })];
  assert.equal(dailyDue([], '06:30', at('2026-12-08T06:20:00Z')), false);   // too early
  assert.equal(dailyDue([], '06:30', at('2026-12-08T06:30:00Z')), true);
  assert.equal(dailyDue(runs, '06:30', at('2026-12-08T06:40:00Z')), false); // already started
  assert.equal(dailyDue([], '06:30', at('2026-12-08T13:00:00Z')), false);   // window passed
  // A push (a code change re-rendering) is not the day's run.
  assert.equal(dailyDue([run('2026-12-08T06:35:00Z', { event: 'push' })], '06:30',
    at('2026-12-08T06:40:00Z')), true);
});

test('two slots of one workflow: the morning run does not count for the evening slot', () => {
  const morning = [run('2026-12-08T06:01:00Z', { event: 'workflow_dispatch' })];
  assert.equal(dailyDue(morning, '06:00', at('2026-12-08T06:20:00Z')), false);
  assert.equal(dailyDue(morning, '13:00', at('2026-12-08T13:00:00Z')), true);
  const both = [...morning, run('2026-12-08T13:02:00Z')];                   // GitHub's cron came
  assert.equal(dailyDue(both, '13:00', at('2026-12-08T13:10:00Z')), false);
});

test('a tick at noon IST starts the noon jobs and nothing else', async () => {
  const now = at('2026-12-08T06:30:00Z');
  const { gh, dispatched } = fakeGitHub({
    'breaking.yml': [run('2026-12-08T06:01:00Z', { event: 'workflow_dispatch' })],
    'editor.yml': [run('2026-12-08T01:31:00Z', { event: 'workflow_dispatch' })],
  });
  const started = await tick(now, gh);
  assert.deepEqual(started.sort(), ['breaking-archive.yml', 'daily-snapshot.yml']);
  assert.deepEqual(dispatched.sort(), started);
});

test('news and /breaking run twice a day, not hourly', async () => {
  const runs = {};
  const starts = { 'fetch-news.yml': 0, 'breaking.yml': 0 };
  for (let m = 0; m < 24 * 60; m += 10) {
    const now = new Date(Date.UTC(2026, 11, 8, 0, m));
    const { gh, dispatched } = fakeGitHub(runs);
    await tick(now, gh);
    for (const wf of dispatched) {
      (runs[wf] ||= []).push(run(now.toISOString().replace(/\.\d{3}Z$/, 'Z'), { event: 'workflow_dispatch' }));
      if (wf in starts) starts[wf] += 1;
    }
  }
  assert.deepEqual(starts, { 'fetch-news.yml': 1, 'breaking.yml': 2 });
  assert.equal(runs['daily-snapshot.yml'].length, 1);   // the noon run fetches news too
  assert.equal(runs['editor.yml'].length, 1);
});

test('a GitHub error is logged, and the other jobs still run', async () => {
  const now = at('2026-12-08T06:30:00Z');
  const lines = [];
  const gh = async (path, opts = {}) => {
    if (path.includes('daily-snapshot.yml/runs')) return { status: 401, json: {} };
    if (opts.method === 'POST') return { status: 204, json: {} };
    return { status: 200, json: { workflow_runs: [] } };
  };
  const started = await tick(now, gh, (l) => lines.push(l));
  assert.ok(started.includes('breaking-archive.yml'));
  assert.ok(lines.some((l) => l.includes('daily-snapshot.yml') && l.includes('401')));
});
