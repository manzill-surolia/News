# CLAUDE.md — जयपुर न्यूज़ (Jaipur News)

Architecture notes for this repo so a fresh session can act without re-exploring.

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

## Repository layout

```
index.html                 Live homepage SPA (fetches news.json, auto-refresh) + generated footer
news.json                  Current feed data (regenerated every ~20 min by CI)
scripts/
  fetch-news.js            RSS → news.json (Node, uses fast-xml-parser)
  gen-daily.js             Builds dated snapshot + listing pages + both sitemaps + both RSS feeds
  gen-assets.py            One-off brand assets (favicons, og-image, manifest) — manual
YYYY/MM/DD/index.html      Frozen daily snapshot pages (e.g. 2026/07/06/)
YYYY/index.html            Year listing page  }  rebuilt from disk on every gen-daily run
YYYY/MM/index.html         Month listing page }
archive/index.html         "All editions" listing page (rebuilt every run)
sitemap/index.html         HTML sitemap: every page (main, related, feeds, year→month→day) (rebuilt every run)
sitemap.xml                Standard sitemap (home + all archive pages)
news-sitemap.xml           Google News sitemap (news: namespace, last-2-day editions)
feed.xml                   RSS 2.0 headlines feed (all news.json items; refreshed every run)
editions.xml               RSS 2.0 daily-editions feed (one item per snapshot, newest 50)
robots.txt                 Points at both sitemaps
CNAME                      news.manzill.com
site.webmanifest, *.png, favicon.*, og-image.png   Brand assets (from gen-assets.py)
.github/workflows/
  fetch-news.yml           Cron */20 min: refresh feed (+ self-heal today's snapshot)
  daily-snapshot.yml       Cron 06:30 UTC (= noon IST): authoritative daily snapshot
backup/                    Legacy static HTML — NOT used by the live site, ignore
```

## Data model — `news.json`

```json
{ "generated_at": "<ISO>",
  "sections": [ { "id": "jaipur", "label": "जयपुर",
                  "items": [ { "title", "link", "pubDate", "description", "image", "source" } ] } ] }
```

Six sections, each up to 20 items, in this fixed order:
`jaipur (जयपुर)`, `india (भारत)`, `world (विश्व)`, `sport (खेल)`, `business (व्यापार)`,
`ent (मनोरंजन)`. Both the homepage and the generator read `id`/`label` straight from
`news.json`.

## How it updates (data flow)

- **`fetch-news.yml`** — cron `*/20 * * * *` (also on push to `main` that touches the
  script). Runs `fetch-news.js` → rewrites `news.json`, then runs `gen-daily.js` with
  `SNAPSHOT_ONLY_IF_MISSING=1` (a self-healing net that creates today's dated page if the
  noon cron missed it, otherwise a no-op). Commits `chore: refresh news feed`.
- **`daily-snapshot.yml`** — cron `30 6 * * *` = 12:00 IST (+ manual dispatch). The
  authoritative `gen-daily.js` run: writes today's snapshot and rebuilds all listing
  pages + `sitemap/` + both sitemaps + `editions.xml` + the homepage footer.
  Commits `chore: daily news snapshot`.
- **RSS feeds** — `feed.xml` (combined live headlines, all `news.json` items) is written on
  **every** `gen-daily.js` run, *before* the `SNAPSHOT_ONLY_IF_MISSING` early-return, so it
  refreshes with the every-20-min feed job. `editions.xml` (one item per daily snapshot,
  newest 50) is rebuilt with the sitemaps in the full run. Both are committed by the same
  `git add -A` step — no workflow changes needed. Advertised via `<link rel="alternate">`.
- **Deploy:** every push to `main` triggers GitHub's built-in **"pages build and
  deployment"** workflow. No custom deploy config.
- **Homepage** additionally re-fetches `news.json` client-side every 5 min while visible
  (`index.html` `load()` / `setInterval`), so the live page stays fresh between deploys.
- **Breaking strip** (top of `index.html`) is not from `news.json`: `loadBreakingTitle()` reads
  `lead.headline` from www.manzill.com's `/breaking` `state.json` (separate `Manzill` repo,
  cache-busted), and its `अपडेट:` stamp + `?v=` link version come from that state's
  `generated_at`. An open `/breaking` tab can lag the strip by up to ~15 min (its meta refresh +
  HTTP cache) — that's expected, not a sync bug.

`fetch-news.js` is defensive: it dedups items by normalized title, **keeps the previous
section's items if a source returns empty**, and **refuses to overwrite `news.json` if
all sources return zero**.

## The generator — `scripts/gen-daily.js`

Pure Node string templating, **no dependencies**. Reads `news.json`, writes HTML.

Key pieces:
- `pageHead({title, description, canonical, jsonLd})` — shared `<head>` (+ inline
  `BASE_CSS`); injects optional JSON-LD.
- `renderSection` / `imageCard` / `textCard` — card rendering. `TEXT_ONLY = {jaipur}`
  renders as text cards; others get image cards.
- `buildDailyPage` (adds a `NewsArticle` JSON-LD via `newsArticleJsonLd`),
  `buildArchivePage`, `buildMonthPage`, `buildYearPage`.
- `buildSitemap` (all pages) and `buildNewsSitemap` (only editions ≤ 2 days old).
- `buildRssFeed` (RSS 2.0 headlines from `news.json`, newest-first) and `buildEditionsFeed`
  (RSS 2.0, one item per snapshot). `rfc822` / `editionPubDate` format RFC-822 dates for them.
- `scanEditions()` discovers dated pages by walking `YYYY/MM/DD/` folders.
- `dayNavBlock` / `patchDayNav` — the daily pages' header edition nav (`← पिछला अंक` /
  `अगला अंक →`), wrapped in `<!-- day-nav:start/end -->` markers. `patchDayNav` rewrites
  just that strip on an already-written (frozen) page from the editions list, so the
  forward arrow gains the real next edition once it exists (home is only the latest
  page's fallback). See the invariant below.
- `rebuildSitePages(editions, today)` — the full-run tail of `main()`: listing pages,
  `sitemap/`, both XML sitemaps, `editions.xml`, `patchDayNav` on every daily page and
  `patchHomeLinks`. It never writes a day's news content, so it can be run on its own to
  apply a template change **without overwriting today's noon snapshot** (running the
  whole script after noon would re-snapshot today with the current feed):
  `node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"`
- **Site links** — `RELATED_LINKS` (ब्रेकिंग न्यूज़ → www.manzill.com/breaking/), `FEED_LINKS`
  and `SITEMAP_FILES` are shared by:
  - `homeLinksBlock` / `patchHomeLinks` — the **homepage footer** (संबंधित पेज → साइटमैप →
    फ़ीड्स), generated into `index.html` between `<!-- home-links:start/end -->` markers.
    It carries the latest-edition card and the year/month chips, so it is refreshed on each
    full run. **Don't hand-edit inside the markers** — edit `homeLinksBlock` and run the
    one-off above. The footer CSS lives in `index.html`'s `<style>`.
  - `buildSitemapPage` — the HTML sitemap `/sitemap/` (all pages, newest first). Its card/
    chip CSS is `LINKS_CSS`, passed via `pageHead({ extraCss })` so other pages' CSS is
    unchanged. Keep `LINKS_CSS` and the matching rules in `index.html` in sync.
- **Listing** pages (`archive/`, `YYYY/`, `YYYY/MM/`) carry the `जयपुर न्यूज़ आर्काइव`
  eyebrow label; **daily** pages and `/sitemap/` do not (daily pages use the prev/next nav
  instead). All generated pages have **no footer** (the site-links footer lives only on
  `index.html`).

### ⚠️ Critical invariant: past dated pages are FROZEN

`gen-daily.js` only (re)writes **today's** `YYYY/MM/DD/` page. Older snapshots are frozen
and their **news content cannot be regenerated from data** — there is no historical
`news.json`; each day's news is baked into its HTML. **To change an old snapshot's content
you must edit that file directly (a backfill).** Listing pages (`archive/`, `YYYY/`,
`YYYY/MM/`), `sitemap/`, both XML sitemaps and the homepage footer *are* rebuilt from disk on
every full run, so template changes to them apply automatically.

**One exception:** the header edition-nav strip (between `<!-- day-nav:start/end -->`) of
*every* daily page is re-derived from the editions list and re-patched on each run by
`patchDayNav` (this is how a page's `अगला अंक →` starts as home and later points to the
real next edition). Pages predating this feature lack the markers, so `patchDayNav` skips
them — they need a one-time backfill (add the markers + nav + `.day-nav`/`.nav-link` CSS)
before the auto-patcher can maintain them.

## Conventions

- **Language/brand:** Hindi (`hi-IN`); palette `#b71c1c` (red) + `#f5b400` (gold); "ज"
  logo. All timestamps/labels are IST; daily snapshots are the "noon 12 बजे" edition.
- **Intentional duplication:** `index.html` (SPA) and `gen-daily.js` (static) each carry
  their own copy of the card/section patterns. Homepage cards link out and it keeps its own
  breaking-news card + site-links footer; archive pages are plain-text and have neither.
  When changing shared look-and-feel, update **both**.
- **SEO surface:** per-page `<title>`/description, `rel=canonical`, OG/Twitter, `robots:
    index,follow`, two sitemaps, two RSS feeds (`feed.xml`, `editions.xml`) advertised via
  `<link rel="alternate" type="application/rss+xml">` in both `index.html` and `pageHead`,
  `NewsMediaOrganization` JSON-LD on the homepage + `NewsArticle` on daily pages. Google News
  inclusion additionally requires claiming the site in **Google Publisher Center** (manual,
  off-repo).

## Common tasks

- **Change how daily/archive pages look** → edit the builders in `scripts/gen-daily.js`,
  run `node scripts/gen-daily.js`, then **backfill any existing frozen `YYYY/MM/DD/`
  pages** by editing them directly (they won't be regenerated).
- **Change the homepage footer / `/sitemap/` links** → edit `RELATED_LINKS` / `FEED_LINKS` /
  `SITEMAP_FILES` or `homeLinksBlock` / `buildSitemapPage` in `scripts/gen-daily.js`, then run
  the `rebuildSitePages` one-off (see the generator section) and commit `index.html` +
  `sitemap/`.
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
