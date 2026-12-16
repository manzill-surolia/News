// The on-time timer: what to start, and when. scripts/timer/worker.mjs runs
// tick() every 10 minutes as the Cloudflare Worker "news-timer".
//
// Why: GitHub drops most scheduled runs in this repository. On 7 Dec 2026 it ran
// 5 of ~26 /breaking slots and 2 of 39 news slots; the 07:00 editorial came at
// 16:12 IST, and the noon snapshot had not run by evening. A Worker's cron fires
// on time, so it starts the workflows itself (workflow_dispatch, with GH_TOKEN, a
// fine-grained token: this repository, Actions read and write).
//
// Fixed slots (owner, 16 Dec 2026): by 16 Dec this repository had used ~2,100 of
// the account's 3,000 free Actions minutes (most of them on Pages builds, one per
// commit), and every job stopped. So news and /breaking run twice a day instead
// of hourly, and the repository is public. Each slot starts its workflow once,
// unless a run (other than a push) has already started since the slot's time —
// GitHub's own crons (kept as a fallback) count, so the two never double up.

export const REPO = 'manzill-surolia/News';

// Started once a day at this UTC time, one entry per slot.
export const DAILY = [
  { wf: 'editor.yml', at: '01:30' },            // 07:00 IST editorial
  { wf: 'breaking.yml', at: '06:00' },          // 11:30 IST /breaking (feeds the noon snapshot)
  { wf: 'daily-snapshot.yml', at: '06:30' },    // 12:00 IST news fetch + News snapshot
  { wf: 'breaking-archive.yml', at: '06:30' },  // 12:00 IST /breaking snapshot
  { wf: 'breaking.yml', at: '13:00' },          // 18:30 IST /breaking
  { wf: 'fetch-news.yml', at: '13:30' },        // 19:00 IST news fetch
];
export const DAILY_WINDOW = 6 * 60;   // minutes after `at` a missed slot is still started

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

/** True when a slot is due: past its time, within the window, and no run
 *  (other than a push) has started since its time today. */
export function dailyDue(runs, at, now) {
  const start = atToday(now, at);
  const late = minutesBetween(start, now);
  if (late < 0 || late > DAILY_WINDOW) return false;
  const since = start.getTime() - 10 * MIN;
  return !runs.some((r) => r.event !== 'push' && Date.parse(r.created_at) >= since);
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

  const startOfDay = atToday(now, '00:00').toISOString().replace(/\.\d{3}Z$/, 'Z');
  for (const job of DAILY) {
    try {
      if (dailyDue(await runsOf(job.wf, `&created=%3E%3D${startOfDay}`), job.at, now)) {
        await start(job.wf, `daily at ${job.at} UTC`);
      }
    } catch (err) { log(String(err.message || err)); }
  }
  return started;
}
