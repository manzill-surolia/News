// The on-time timer: what to start, and when. scripts/timer/worker.mjs runs
// tick() every 10 minutes as the Cloudflare Worker "news-timer".
//
// Why: GitHub drops most scheduled runs in this repository. On 7 Dec 2026 it ran
// 5 of ~26 /breaking slots and 2 of 39 news slots; the 07:00 editorial came at
// 16:12 IST, and the noon snapshot had not run by evening. A Worker's cron fires
// on time, so it starts the workflows itself (workflow_dispatch, with GH_TOKEN, a
// fine-grained token: this repository, Actions read and write).
//
// Gap-based: a job is started when its newest run, by any trigger, is older than
// its interval — GitHub's own scheduled runs (kept as a fallback) count, so the
// two never double up. Nothing is started while a run of that job is queued or
// running.
//
// Budget: the repository is private, so every run uses GitHub Pro's 3,000 free
// Actions minutes a month (owner's choice, 7 Dec 2026: stay private). A /breaking
// run costs about 5 minutes, a news run 1. While this month's estimated use is
// above its pro-rata share of BUDGET, the intervals double.

export const REPO = 'manzill-surolia/News';
export const BUDGET = 2600;   // minutes a month; leaves ~400 of 3,000 for PR checks
export const PER_DAY = 8;     // daily jobs (editorial, snapshots, SEO check), minutes a day

// Started when their newest run is this many minutes old.
export const EVERY = [
  { wf: 'fetch-news.yml', minutes: 60, cost: 1 },   // news.json + homepage picks, hourly
  { wf: 'breaking.yml', minutes: 180, cost: 5 },    // /breaking, every 3 hours
];

// Started once a day at this UTC time, unless a run (not a push) started since.
export const DAILY = [
  { wf: 'editor.yml', at: '01:30' },            // 07:00 IST editorial
  { wf: 'daily-snapshot.yml', at: '06:30' },    // 12:00 IST News snapshot
  { wf: 'breaking-archive.yml', at: '06:30' },  // 12:00 IST /breaking snapshot
];
export const DAILY_WINDOW = 6 * 60;   // minutes after `at` a missed daily job is still started

const SLACK = 5;   // minutes: a tick may land just short of the interval
const ACTIVE = new Set(['queued', 'in_progress', 'waiting', 'pending', 'requested']);
const MIN = 60 * 1000;

const runsPath = (wf, query = '') =>
  `/repos/${REPO}/actions/workflows/${wf}/runs?per_page=10${query}`;

/** Minutes between two times. */
const minutesBetween = (a, b) => (b - a) / MIN;

/** `HH:MM` today (UTC) as a Date. */
export function atToday(now, hhmm) {
  const [h, m] = hhmm.split(':').map(Number);
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), h, m));
}

/** True when an every-N-minutes job is due, given its newest runs (newest first). */
export function everyDue(runs, minutes, now) {
  if (runs.some((r) => ACTIVE.has(r.status))) return false;
  if (!runs.length) return true;
  const newest = Math.max(...runs.map((r) => Date.parse(r.created_at)));
  return minutesBetween(newest, now) >= minutes - SLACK;
}

/** True when a daily job is due: past its time, within the window, and no run
 *  (other than a push) has started since its time today. */
export function dailyDue(runs, at, now) {
  const start = atToday(now, at);
  const late = minutesBetween(start, now);
  if (late < 0 || late > DAILY_WINDOW) return false;
  const since = start.getTime() - 10 * MIN;
  return !runs.some((r) => r.event !== 'push' && Date.parse(r.created_at) >= since);
}

/** This month's estimated Actions minutes, and its pro-rata share of BUDGET. */
export function budget(counts, now) {
  const first = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1);
  const next = Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 1);
  const days = minutesBetween(first, now) / (24 * 60);
  const used = EVERY.reduce((sum, job) => sum + (counts[job.wf] || 0) * job.cost, 0)
    + PER_DAY * days;
  // One day of headroom, so the first hours of a month are not "over" at once.
  const share = Math.min(BUDGET, BUDGET * (now - first + 24 * 60 * MIN) / (next - first));
  return { used: Math.round(used), share: Math.round(share), over: used > share };
}

/**
 * One tick: start what is due. `gh(path, {method, body})` calls the GitHub REST
 * API and resolves to {status, json}. Returns the workflows it started.
 */
export async function tick(now, gh, log = () => {}) {
  const started = [];
  const runsOf = async (wf, query) => {
    const res = await gh(runsPath(wf, query));
    if (res.status !== 200) throw new Error(`${wf}: listing runs answered ${res.status}`);
    return res.json.workflow_runs || [];
  };
  const start = async (wf, why) => {
    const res = await gh(`/repos/${REPO}/actions/workflows/${wf}/dispatches`,
      { method: 'POST', body: { ref: 'main' } });
    if (res.status === 204) {
      started.push(wf);
      log(`started ${wf} (${why})`);
    } else {
      log(`could not start ${wf}: GitHub answered ${res.status}`);
    }
  };

  for (const job of DAILY) {
    try {
      const startOfDay = atToday(now, '00:00').toISOString().replace(/\.\d{3}Z$/, 'Z');
      if (dailyDue(await runsOf(job.wf, `&created=%3E%3D${startOfDay}`), job.at, now)) {
        await start(job.wf, `daily at ${job.at} UTC`);
      }
    } catch (err) { log(String(err.message || err)); }
  }

  let stretch = 1;
  let checked = false;
  for (const job of EVERY) {
    try {
      const runs = await runsOf(job.wf);
      if (!everyDue(runs, job.minutes, now)) continue;
      if (!checked) {
        checked = true;
        const first = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1))
          .toISOString().replace(/\.\d{3}Z$/, 'Z');
        const counts = {};
        for (const j of EVERY) {
          const res = await gh(`/repos/${REPO}/actions/workflows/${j.wf}/runs?per_page=1&created=%3E%3D${first}`);
          counts[j.wf] = res.status === 200 ? res.json.total_count || 0 : 0;
        }
        const b = budget(counts, now);
        if (b.over) {
          stretch = 2;
          log(`budget: ~${b.used} min used this month, share so far ${b.share} — intervals doubled`);
        }
      }
      if (stretch === 1 || everyDue(runs, job.minutes * stretch, now)) {
        await start(job.wf, `every ${job.minutes * stretch} min`);
      }
    } catch (err) { log(String(err.message || err)); }
  }
  return started;
}
