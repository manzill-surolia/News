// node --test scripts/timer/  — the timer's decisions against a fake GitHub.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { budget, dailyDue, everyDue, tick } from './plan.mjs';

const at = (iso) => new Date(iso);
const run = (created_at, extra = {}) => ({ created_at, status: 'completed', event: 'schedule', ...extra });

// A fake GitHub: runs per workflow file, month totals, and a log of dispatches.
function fakeGitHub(runs = {}, totals = {}) {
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
    if (path.includes('per_page=1&')) return { status: 200, json: { total_count: totals[wf] || 0 } };
    const since = decodeURIComponent((path.match(/created=([^&]+)/) || [])[1] || '').replace('>=', '');
    const list = (runs[wf] || []).filter((r) => !since || r.created_at >= since);
    return { status: 200, json: { workflow_runs: list } };
  };
  return { gh, dispatched };
}

test('an hourly job is due an hour after its newest run, whatever started it', () => {
  const now = at('2026-12-08T10:00:00Z');
  assert.equal(everyDue([run('2026-12-08T09:30:00Z')], 60, now), false);
  assert.equal(everyDue([run('2026-12-08T09:04:00Z', { event: 'workflow_dispatch' })], 60, now), true);
  assert.equal(everyDue([], 60, now), true);
});

test('nothing is started while a run is queued or running', () => {
  const now = at('2026-12-08T10:00:00Z');
  assert.equal(everyDue([run('2026-12-08T06:00:00Z', { status: 'queued' })], 60, now), false);
  assert.equal(everyDue([run('2026-12-08T06:00:00Z', { status: 'in_progress' })], 60, now), false);
});

test('a daily job starts once, after its time and within the window', () => {
  const runs = [run('2026-12-08T06:31:00Z', { event: 'workflow_dispatch' })];
  assert.equal(dailyDue([], '06:30', at('2026-12-08T06:20:00Z')), false);   // too early
  assert.equal(dailyDue([], '06:30', at('2026-12-08T06:30:00Z')), true);
  assert.equal(dailyDue(runs, '06:30', at('2026-12-08T06:40:00Z')), false); // already started
  assert.equal(dailyDue([], '06:30', at('2026-12-08T13:00:00Z')), false);   // window passed
  // A push (a code change re-rendering) is not the day's run.
  assert.equal(dailyDue([run('2026-12-08T06:35:00Z', { event: 'push' })], '06:30',
    at('2026-12-08T06:40:00Z')), true);
});

test('the budget allows its pro-rata share, with a day of headroom', () => {
  const now = at('2026-12-16T00:00:00Z');   // ~half of December gone
  assert.equal(budget({ 'breaking.yml': 120, 'fetch-news.yml': 360 }, now).over, false);
  assert.equal(budget({ 'breaking.yml': 300, 'fetch-news.yml': 720 }, now).over, true);
  assert.equal(budget({ 'breaking.yml': 1 }, at('2026-12-01T00:10:00Z')).over, false);
});

test('a tick starts what is due and nothing else', async () => {
  const now = at('2026-12-08T06:30:00Z');   // noon IST
  const { gh, dispatched } = fakeGitHub({
    'fetch-news.yml': [run('2026-12-08T05:20:00Z')],                  // 70 min old: due
    'breaking.yml': [run('2026-12-08T05:00:00Z')],                    // 90 min old: not due
    'editor.yml': [run('2026-12-08T01:31:00Z', { event: 'workflow_dispatch' })],
  });
  const started = await tick(now, gh);
  assert.deepEqual(started.sort(), ['breaking-archive.yml', 'daily-snapshot.yml', 'fetch-news.yml']);
  assert.deepEqual(dispatched.sort(), started);
});

test('over budget, the intervals double', async () => {
  const now = at('2026-12-08T14:00:00Z');            // past every daily job's window
  const runs = {
    'fetch-news.yml': [run('2026-12-08T12:50:00Z')],   // 70 min: due hourly, not two-hourly
    'breaking.yml': [run('2026-12-08T07:00:00Z')],     // 7 h: due either way
  };
  const { gh, dispatched } = fakeGitHub(runs, { 'breaking.yml': 400, 'fetch-news.yml': 300 });
  await tick(now, gh);
  assert.deepEqual(dispatched, ['breaking.yml']);
});

test('a GitHub error is logged, and the other jobs still run', async () => {
  const now = at('2026-12-08T10:00:00Z');
  const lines = [];
  const gh = async (path, opts = {}) => {
    if (path.includes('fetch-news.yml/runs')) return { status: 401, json: {} };
    if (opts.method === 'POST') return { status: 204, json: {} };
    if (path.includes('per_page=1&')) return { status: 200, json: { total_count: 0 } };
    return { status: 200, json: { workflow_runs: [] } };
  };
  const started = await tick(now, gh, (l) => lines.push(l));
  assert.ok(started.includes('breaking.yml'));
  assert.ok(lines.some((l) => l.includes('fetch-news.yml') && l.includes('401')));
});
