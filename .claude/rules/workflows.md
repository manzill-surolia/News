---
paths:
  - ".github/workflows/**"
  - "scripts/fetch-news.js"
  - "scripts/editor/kick_if_missing.sh"
  - "scripts/timer/**"
---

# Workflows, cadence and data flow

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

## How it updates (data flow)

**One breaking story a day (owner, 25 Dec 2026).** `breaking.yml` does one full run, at 11:30 IST.
Its `keys` job makes every later scheduled or timer-started run step aside once one has succeeded
since 06:00 UTC, so the 18:30 slot is only a retry and the timer needed no change. `force: true`,
`dry_run`, `probe_feeds` and a push that changes the generator go ahead. See `.claude/rules/breaking.md`.

**Who starts the jobs:** the **on-time timer** (see below) by `workflow_dispatch`, because GitHub
runs only a fraction of this repo's crons. The crons stay as the fallback.

**Cadence: news and /breaking twice a day (owner, 16 Dec 2026).** Until then news was fetched
hourly and /breaking every 3 h (plus hourly crons). By 16 Dec this repo had used ~2,100 of the
account's 3,000 free Actions minutes (GitHub Pro via the student plan; **~1,200 of them on "pages
build and deployment"**: 3 billed jobs per build, one build per push), and every job stopped. The
owner made the repo **public** (free Actions minutes) and cut the cadence. **Every push costs a
Pages build, so commit only when something changed**; don't bring back hourly jobs.

| UTC / IST | Job |
|---|---|
| 01:30 / 07:00 | `editor.yml` |
| 06:00 / 11:30 | `breaking.yml` (the day's story page + every /breaking listing) |
| 06:30 / 12:00 | `daily-snapshot.yml` (**fetches news first**) + `breaking-archive.yml` (re-checks the listings; normally no commit) |
| 13:00 / 18:30 | `breaking.yml` **retry**: steps aside (~10 s) when a run succeeded since 11:30 |
| 13:30 / 19:00 | `fetch-news.yml` |

- **`fetch-news.yml`** — cron `30 13 * * *` (also on push to `main` that touches the
  script). Runs `fetch-news.js` → rewrites `news.json` **only when a headline is new**
  (`sameNews`: every section's link + title set unchanged → the file is left alone), then runs
  `gen-daily.js` with `SNAPSHOT_ONLY_IF_MISSING=1` (a self-healing net that creates today's dated
  page if the noon run missed it, otherwise a no-op). **Commits `chore: refresh news feed` only
  when `news.json` or a dated page changed** — `feed.xml` / homepage-pick changes alone are not
  pushed (they ride along with the next commit). A scheduled run steps aside when the timer
  already started this workflow in the last 90 min (`gate` step).
- **`daily-snapshot.yml`** — cron `30 6 * * *` = 12:00 IST (+ manual dispatch). The
  authoritative `gen-daily.js` run, **after its own `fetch-news.js`** (the noon fetch; a failed
  fetch is non-fatal and snapshots the last `news.json`): writes today's snapshot and rebuilds all listing
  pages + `sitemap/` + both sitemaps + `editions.xml` + the footer on every page.
  Commits `chore: daily news snapshot`.
- **RSS feeds** — `feed.xml` (combined live headlines, all `news.json` items) is written on
  **every** `gen-daily.js` run, *before* the `SNAPSHOT_ONLY_IF_MISSING` early-return, so it
  refreshes with the evening feed job. `editions.xml` (one item per daily snapshot,
  newest 50) is rebuilt with the sitemaps in the full run. Both are committed by the same
  `git add -A` step — no workflow changes needed. Advertised via `<link rel="alternate">`.
- **Homepage `<title>` + meta description** are re-patched on **every** `gen-daily.js` run
  (`patchHomeMeta`, right after `feed.xml`, before the early-return). Since 7 Dec 2026 they are
  **fixed text** (see `homeMeta` below), so the patch is a no-op unless the constants change.
- **Deploy:** every push to `main` triggers GitHub's built-in **"pages build and
  deployment"** workflow. No custom deploy config.
- **Homepage** additionally re-fetches `news.json` client-side every 5 min while visible
  (`index.html` `load()` / `setInterval`), so the live page stays fresh between deploys.
