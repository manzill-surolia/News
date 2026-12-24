---
paths:
  - "scripts/timer/**"
---

# On-time timer

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

## On-time timer — Cloudflare Worker `news-timer` (`scripts/timer/`)

Added 7 Dec 2026. **Why:** GitHub drops most scheduled runs in this repo. On 7 Dec it ran
5 of ~26 /breaking slots and 2 of 39 news slots; the 07:00 editorial came at 16:12 IST, and the noon
snapshot hadn't run by evening. A Cloudflare Worker cron fires on time, so it starts the workflows
itself (`workflow_dispatch`) through the GitHub REST API.

- **What it starts** (`plan.mjs`, ticks every 10 min, cron `*/10 * * * *`): **fixed slots**
  (`DAILY`, one entry per slot — see the cadence table in "How it updates"). A slot starts its
  workflow once, if no non-push run has started since the slot's time (GitHub's own scheduled
  runs count, so the two never double up), and only within 6 h (`DAILY_WINDOW`). Editorial
  retries stay with `kick_if_missing.sh`. (Until 16 Dec 2026 it was gap-based — news hourly,
  /breaking every 3 h — with a minutes budget; both were removed with the twice-a-day cadence.)
- **GitHub's crons stay as the fallback.** A late scheduled run must not redo the noon snapshot
  with evening news. So `daily-snapshot.yml` and `breaking-archive.yml` start with a `gate` job: a
  **scheduled** run steps aside once a run has succeeded since the last 06:20 UTC.
  `workflow_dispatch` runs always go ahead.
- **Secret `GH_TOKEN`** is a fine-grained token for this repo only, with **Actions: Read and
  write**. The owner keeps it in the Worker's settings (Cloudflare dashboard → Workers & Pages →
  news-timer → Settings → Variables and Secrets). Claude never sees it. **When it is missing or
  expired**, the last step of `daily-snapshot.yml` opens the issue **"On-time timer is not
  running"** with the steps (no timer-started `breaking.yml` run in the 3 h before noon). The issue closes itself
  once the timer is back.
- **Change it:** edit `plan.mjs` (tests: `node --test scripts/timer/plan.test.mjs`, also in
  `seo-checks.yml`). Then deploy with `bash scripts/timer/deploy.sh` (Cloudflare API; keeps the
  secret; in a Claude session the proxy supplies the Cloudflare token). The Worker has no fetch
  handler and no workers.dev URL. Its logs are in Cloudflare → news-timer → Observability.
