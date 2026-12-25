# CLAUDE.md — जयपुर न्यूज़ (Jaipur News)

Architecture notes for this repo so a fresh session can act without re-exploring.

**How these notes are organised (24 Dec 2026, to save tokens):** this file holds only what every
session needs. The detail for each part of the site lives in **`.claude/rules/*.md`**, which
Claude Code loads by itself when a session reads or edits a matching file (each rule's `paths:`
frontmatter). Their text was moved there verbatim. When code or a comment says "see CLAUDE.md,
'<section>'", look the section up here:

| Section (as named in code comments) | File |
|---|---|
| How it updates (data flow), cadence, workflows | `.claude/rules/workflows.md` |
| Data model — `news.json`, The generator — `scripts/gen-daily.js`, homepage picks, Critical invariant (full) | `.claude/rules/news-generator.md` |
| Site-wide footer, Header section nav, Web font, Page scale, `/site-links.css`, Owner's design favorites | `.claude/rules/shared-ui.md` |
| On-time timer | `.claude/rules/timer.md` |
| /breaking | `.claude/rules/breaking.md` |
| /editor | `.claude/rules/editor.md` |
| SEO guard | `.claude/rules/seo.md` |

Enforced, not just written down: `.claude/settings.json` (permissions + hooks) blocks hand-edits
of generated pages, and the skills `/verify`, `/rebuild-site`, `/breaking-health` plus the
`seo-reviewer` subagent carry the routine checks (see "Claude Code setup" below).

## Overview

A **static, auto-updating Hindi news aggregator** for Jaipur, hosted on **GitHub Pages**
at **https://news.manzill.com** (custom domain via `CNAME`). No server, no framework, no
build tool — just Node scripts that emit HTML/JSON, committed straight to `main`.

There are **two faces** that share one data file (`news.json`) and one visual system:

1. **Live homepage** — `index.html`, a client-side SPA. Fetches `news.json` on load and
   auto-refreshes every 5 min. News cards are **hyperlinked** to the source.
2. **Permanent daily archives** — `YYYY/MM/DD/index.html`, frozen noon-IST snapshots,
   plus browsable listing pages `archive/`, `YYYY/`, `YYYY/MM/`. Archive cards are
   **plain text (not linked)** so they're immune to link rot.

Plus a third, separate generator: **`/breaking`** — the live Jaipur accountability page and its
daily archive (`breaking/`), written by a **Python + Groq** pipeline (`scripts/breaking/`).
It moved here from `www.manzill.com/breaking` (Manzill repo) in Dec 2026; the old URLs are
redirect stubs there. See "/breaking" below. Every page here — News, /breaking and /editor — has the same
three-tab red-header nav (see "Header section nav").

And a fourth: **`/editor`** — the daily Jaipur editorial (07:00 IST), Markdown sources rendered
to static HTML by a **Python + Gemini** pipeline (`scripts/editor/`). Moved here from
`editor.manzill.com` (manzill-surolia/Editorial, a Jekyll site) in Dec 2026. See "/editor" below.

## Repository layout

```
index.html                 Live homepage SPA (fetches news.json, auto-refresh) + generated title/description + footer
site-links.css             Shared styles for the site-wide footer, the header section nav + /sitemap/ page (single source)
sec-nav.js                 Fills every header's "पुराने …" dropdown from its section's editions.json
news.json                  Current feed data (fetched twice a day: 12:00 + 19:00 IST)
scripts/
  fetch-news.js            RSS → news.json (Node, uses fast-xml-parser)
  gen-daily.js             Builds dated snapshot + listing pages + both sitemaps + both RSS feeds
  gen-assets.py            One-off brand assets (favicons, og-image, manifest) — manual
  check_seo.py             SEO guard over every page/sitemap/feed on disk (see "SEO guard")
  indexnow.js              Tells Bing/Yandex about new pages at once (warn-only; see "SEO guard")
YYYY/MM/DD/index.html      Frozen daily snapshot pages (e.g. 2026/07/06/)
YYYY/index.html            Year listing page  }  rebuilt from disk on every gen-daily run
YYYY/MM/index.html         Month listing page }
archive/index.html         "All editions" listing page (rebuilt every run)
archive/editions.json      Editions list for the News header dropdown (rebuilt every full run)
sitemap/index.html         HTML sitemap: every page (main, related, feeds, year→month→day) (rebuilt every run)
sitemap.xml                Standard sitemap (home + all archive pages)
news-sitemap.xml           Google News sitemap (news: namespace, last-2-day editions)
feed.xml                   RSS 2.0 headlines feed (all news.json items; refreshed every run)
editions.xml               RSS 2.0 daily-editions feed (one item per snapshot, newest 50)
robots.txt                 Points at all three sitemaps (incl. breaking/news-sitemap.xml)
breaking/                  /breaking output (Python pipeline — see "/breaking"): index.html (live),
                           archive/, YYYYMMDD/ (the day's one page; YYYY/MM/DD/, 12-hex and story/
                           folders = old-URL redirect stubs), rss.xml,
                           news-sitemap.xml, og.png, icon-512.png
scripts/breaking/          The /breaking generator package (stdlib-only Python), templates/,
                           tests/, data/ (state.json, feeds.json, topics.json)
scripts/build_breaking.py, build_breaking_archive.py, check_breaking_page.py, check_breaking_health.py
                           /breaking CLIs; scripts/requirements.txt = tzdata only
editor/                    /editor output (see "/editor"): index.html (latest), YYYYMMDD/, archive/,
                           about|contact|privacy|terms/, rss.xml, feed.xml (Atom), news-sitemap.xml,
                           editions.json, assets/ (style.css, icons), site.webmanifest
scripts/editor/            The /editor generator package: _editorials/YYYY/MM/YYYY-MM-DD.md (sources),
                           pages/*.md, render.py, generate_editorial.py, fetch_news.py, tests/,
                           requirements.txt (feedparser, openai, python-dateutil — generation only)
scripts/build_editor.py    /editor CLI
scripts/timer/             The on-time timer (Cloudflare Worker "news-timer", see "On-time timer"):
                           plan.mjs (decisions), worker.mjs, plan.test.mjs, deploy.sh
CNAME                      news.manzill.com
20d26c6a62ff694f3f8c1104756928f2.txt   IndexNow key file (public by protocol; = indexnow.js KEY)
site.webmanifest, *.png, favicon.*, og-image.png   Brand assets (from gen-assets.py)
.github/workflows/
  fetch-news.yml           Cron 13:30 UTC (= 19:00 IST): evening feed refresh (+ self-heal today's snapshot)
  daily-snapshot.yml       Cron 06:30 UTC (= noon IST): authoritative daily snapshot
  breaking.yml             Cron 06:00 UTC (11:30 IST; 13:00 UTC = retry if that failed): the day's /breaking story (Groq; secrets NEWSBREAKING1-3)
  breaking-archive.yml     06:30 UTC (timer): re-check /breaking's listings; commits only a difference
  breaking-checks.yml      PRs touching /breaking: unit tests, offline build, page contract
  editor.yml               Cron 01:30 UTC (= 07:00 IST): daily editorial (/editor)
  seo-checks.yml           Every PR: scripts/check_seo.py over the whole site (+ indexnow.js parses, editor tests)
backup/                    Legacy static HTML — NOT used by the live site, ignore
.claude/                   Claude Code config (see "Claude Code setup"): settings.json, hooks/,
                           rules/ (path-scoped notes), skills/, agents/
```

## How it updates — the short version

Full detail: `.claude/rules/workflows.md`.

- The **on-time timer** (Cloudflare Worker, `.claude/rules/timer.md`) starts the jobs by
  `workflow_dispatch`; GitHub's crons are only the fallback.
- **Cadence: news twice a day, one breaking story a day (owner, 25 Dec 2026).** 07:00 IST editorial ·
  11:30 /breaking · 12:00 noon snapshot (fetches news first) + /breaking listings check · 18:30 /breaking retry ·
  19:00 news refresh.
- **Every push to `main` costs a GitHub Pages build** (Actions minutes ran out on 16 Dec 2026):
  commit only when something changed, batch work into few PRs, and don't bring back hourly jobs.

## ⚠️ Never hand-edit generated or frozen output

- **Past dated pages `YYYY/MM/DD/` are FROZEN:** their news content cannot be regenerated (there is
  no historical `news.json`). Only generated strips inside them (day-nav, footer, `/site-links.css`
  link, fonts, page-scale) are re-patched by `patchDailyPage`. A content change to an old page is a
  backfill done **by a script** (e.g. `scripts/backfill-daily-meta.js`). Full rules:
  `.claude/rules/news-generator.md`, "Critical invariant".
- **Generated — change the generator, then regenerate:** `breaking/**` (Python pipeline;
  templates in `scripts/breaking/templates/`), `editor/**` except `editor/assets/` (sources in
  `scripts/editor/`), `archive/`, `sitemap/`, `sitemap.xml`, `news-sitemap.xml`, `feed.xml`,
  `editions.xml`, `news.json`. Inside `index.html`, don't hand-edit between the
  `home-meta`, `home-picks`, `site-links` and `page-scale` markers.
- `.claude/hooks/guard-generated.mjs` blocks Edit/Write on these paths and says which generator to
  use instead.

## Conventions

- **Language/brand:** Hindi (`hi-IN`); palette `#b71c1c` (red) + `#f5b400` (gold); "ज"
  logo. All timestamps/labels are IST; daily snapshots are the "noon 12 बजे" edition.
- **Intentional duplication:** `index.html` (SPA) and `gen-daily.js` (static) each carry
  their own copy of the card/section patterns. Homepage cards link out and it keeps its own
  breaking-news card; archive pages are plain-text. When changing shared look-and-feel,
  update **both**. (Exception: the site-wide footer's markup comes from `siteLinksBlock`
  and its styles from `/site-links.css`, shared by every page.)
- **SEO surface:** per-page `<title>`/description, `rel=canonical`, OG/Twitter, `robots:
    index,follow`, two sitemaps (+ /breaking's own `breaking/news-sitemap.xml`), two RSS feeds
  (`feed.xml`, `editions.xml`; + `breaking/rss.xml`) advertised via
  `<link rel="alternate" type="application/rss+xml">` in both `index.html` and `pageHead`,
  `WebSite` + `NewsMediaOrganization` + `Person` JSON-LD on the homepage + `NewsArticle` on daily
  pages. Google News inclusion additionally requires claiming the site in **Google Publisher
  Center** (manual, off-repo).

## Common tasks

- **Change how daily/archive pages look** → edit the builders in `scripts/gen-daily.js`,
  run `node scripts/gen-daily.js`, then **backfill any existing frozen `YYYY/MM/DD/`
  pages** by editing them directly (they won't be regenerated).
- **Change the site-wide footer / `/sitemap/`** → markup: `siteLinksBlock` / `FEED_LINKS` /
  `SITEMAP_FILES` / `buildSitemapPage` in `scripts/gen-daily.js`, then run the
  `rebuildSitePages` one-off (see the generator section) and commit everything it touches
  (`index.html`, listing pages, `sitemap/`, every `YYYY/MM/DD/` page). Styles only: edit
  `site-links.css` — no regeneration needed.
- **Add / remove a news category or source** → edit `SOURCES` in `scripts/fetch-news.js`
  (`id`/`label` flow through `news.json` to both faces). Keep `TEXT_ONLY` in
  `gen-daily.js` + homepage in sync if a text-only section changes.
- **Regenerate branding** (icons/og-image/manifest) → `python3 scripts/gen-assets.py`
  (needs Pillow built with raqm + Noto Sans Devanagari; not run in CI).
- **Local preview** → `node scripts/gen-daily.js`, then open the emitted HTML files; it's
  a static site (no server needed).

## Deploy

GitHub Pages serves `main`; custom domain via `CNAME` (news.manzill.com). There is **no
build step** beyond the scripts — committing to `main` auto-deploys. A transient
`Deployment failed, try again later.` on the Pages workflow is a known GitHub-side flake:
**re-run the failed job**, don't change code.

## Owner's design favorites — the short version

Same look at 80%, 90% and 100% browser zoom on every page of every owner site (desktop pages are
laid out at a fixed width via the page-scale script; News and /breaking keep the 80% look, D =
1600). Full rules and how to verify: `.claude/rules/shared-ui.md`, "Owner's design favorites".

## Claude Code setup (`.claude/`)

- **`rules/*.md`** — path-scoped notes (table at the top). Check what a session loaded with `/memory`.
- **`settings.json`** — `permissions.allow`: the read-only checks and tests below;
  `permissions.deny`: Edit/Write on generated output. `hooks`: `PreToolUse` runs
  `hooks/guard-generated.mjs` (blocks hand-edits of generated/frozen files with a pointer to the
  generator); `PostToolUse` runs `hooks/syntax-check.mjs` (`node --check` / `py_compile` on an
  edited script). Both hooks are Node, so they work on Windows too.
- **Skills:** `/verify` (the full PR checklist, forked context), `/rebuild-site` (the
  `rebuildSitePages` one-off + idempotency re-run), `/breaking-health [focus]` ("why is the same
  news showing?").
- **Subagent `seo-reviewer`** — read-only, independent review of a generator/template diff.
- Personal overrides go in `.claude/settings.local.json` (git-ignored).

## Verification commands

- `python scripts/check_seo.py` — after any change to a generator, template or URL.
- `node --check scripts/gen-daily.js` (and any edited `.js`); `node --test scripts/timer/plan.test.mjs`.
- The `rebuildSitePages` one-off, run twice (the second run must change nothing):
  `node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"`
- /breaking: `cd scripts && python -m unittest discover -s breaking/tests -t .` ·
  `python scripts/check_breaking_page.py --all` · `python scripts/build_breaking_archive.py --refresh-pages` (twice; no-op).
- /editor: `cd scripts && python -m unittest discover -s editor/tests -t .` ·
  `python scripts/build_editor.py --render-only` (no-op on re-run).

## PR workflow (owner's standing instruction)

The repo owner has asked Claude to **merge its own PRs without waiting for approval** — in this
repo and in every other repo of theirs (e.g. `manzill-surolia/Manzill`, whose `AGENTS.md` says
the same). A change spanning repos gets one PR per repo, each merged after its own checks. After
pushing a change: open the PR, run the checks described above (e.g. `node --check`,
`python scripts/check_seo.py`, the
`rebuildSitePages` one-off with an idempotency re-run, link check, a Playwright look at the
affected pages; for `/breaking` changes also its unit tests, `check_breaking_page.py --all` and an
idempotent `build_breaking_archive.py --refresh-pages` re-run), confirm the PR is mergeable (no conflicts), mark it ready for review and
merge it with a **merge commit** (the repo's existing convention). If something is red or
conflicted, fix it first — never merge a broken or conflicting PR.
