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
                           archive/, YYYY/MM/DD/ (frozen noon snapshots + og.png),
                           <story_id>/ (one page per story that led; story/<id>/ = old-URL stubs), rss.xml,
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
  breaking.yml             Cron 06:00 + 13:00 UTC (11:30 + 18:30 IST): regenerate /breaking (Groq; secrets NEWSBREAKING1-3)
  breaking-archive.yml     Cron 06:30 UTC: freeze /breaking as breaking/YYYY/MM/DD
  breaking-checks.yml      PRs touching /breaking: unit tests, offline build, page contract
  editor.yml               Cron 01:30 UTC (= 07:00 IST): daily editorial (/editor)
  seo-checks.yml           Every PR: scripts/check_seo.py over the whole site (+ indexnow.js parses, editor tests)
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
| 06:00 / 11:30 | `breaking.yml` (the noon /breaking snapshot then holds a fresh story) |
| 06:30 / 12:00 | `daily-snapshot.yml` (**fetches news first**) + `breaking-archive.yml` |
| 13:00 / 18:30 | `breaking.yml` |
| 13:30 / 19:00 | `fetch-news.yml` |

- **`fetch-news.yml`** — cron `30 13 * * *` (also on push to `main` that touches the
  script). Runs `fetch-news.js` → rewrites `news.json` **only when a headline is new**
  (`sameNews`: every section's link + title set unchanged → the file is left alone), then runs
  `gen-daily.js` with `SNAPSHOT_ONLY_IF_MISSING=1` (a self-healing net that creates today's dated
  page if the noon run missed it, otherwise a no-op). **Commits `chore: refresh news feed` only
  when `news.json` or a dated page changed** — `feed.xml` / homepage-pick changes alone are not
  pushed (they ride along with the next commit). A scheduled run steps aside when the timer
  already started this workflow in the last 90 min (`gate` step); `breaking.yml`'s `keys` job does
  the same.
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
- **Homepage picks** (top of `index.html`, between `<!-- home-picks:start/end -->`, written by
  `patchHomePicks` on **every** `gen-daily.js` run and by `rebuildSitePages`): two cards with
  **static links and real headlines** — the leading /breaking story → its story page
  `/breaking/<story_id>/` (`/breaking/` until that page exists), and the newest editorial →
  `/editor/YYYYMMDD/`. Static on purpose (7 Dec 2026): search engines may not run the page's
  JavaScript, and the homepage is the page they crawl most, so this is how a new story or
  editorial is found from it. Don't hand-edit inside the markers; `#breaking-link`,
  `#breaking-title-text`, `#breaking-date`, `#breaking-updated` are used by the script below.
- **Breaking strip** (the first pick) is then refreshed in the browser, not from `news.json`:
  `loadBreakingTitle()` reads `lead.headline` + `lead.story_id` from
  `/scripts/breaking/data/state.json` (same origin, written by the `/breaking` pipeline in this
  repo, cache-busted) and links the story page (else `/breaking/?v=<generated_at>`); its
  `अपडेट:` stamp comes from that state's `generated_at`. An open `/breaking` tab can lag the strip by up to
  ~15 min (its meta refresh + HTTP cache) — that's expected, not a sync bug. **Moving
  `state.json` breaks the strip** — add the new path to the front of `BREAKING_STATE_URLS`.

`fetch-news.js` is defensive: it dedups items by normalized title, **keeps the previous
section's items if a source returns empty**, and **refuses to overwrite `news.json` if
all sources return zero**. It also drops **marketplace listings** (`isListing`: sources such
as Tractor Junction / CarDekho, and titles like "बिक्री के लिए पुराना … ( टीजेएन264958)" or
"… कार जयपुर में ₹7.19 लाख में") that Google News' "जयपुर OR राजस्थान" search returns as news —
on 7 Dec 2026 a used-tractor ad became that day's page `<title>`. Measured on every headline
since September: 5 of 424 dropped, all listings.

## The generator — `scripts/gen-daily.js`

Pure Node string templating, **no dependencies**. Reads `news.json`, writes HTML.

Key pieces:
- `pageHead({title, description, canonical, jsonLd})` — shared `<head>` (+ inline
  `BASE_CSS`, the Google Fonts `FONT_TAGS` and the `/site-links.css` link); injects optional
  JSON-LD.
- `renderSection` / `imageCard` / `textCard` — card rendering. `TEXT_ONLY = {jaipur}`
  renders as text cards; others get image cards.
- `buildDailyPage` (adds a `NewsArticle` JSON-LD via `newsArticleJsonLd`),
  `buildArchivePage`, `buildMonthPage`, `buildYearPage`.
- `dailyMeta(e, data)` — a daily page's `<title>`/description. Title is **`<top Jaipur
  headline> | <date>`**, capped at **`TITLE_MAX` = 60 code points** (the headline is
  word-clipped by `clipTitle` to fit, never ending on a dangling `के/की/में/और…` —
  `DANGLING_WORDS`; Ahrefs Site Audit flags "Title too long" above 60).
  The brand is deliberately *not* in daily titles (it's in `og:site_name` + JSON-LD).
  Description: `<date> की मुख्य खबरें: <headline · headline · …>` clipped (ellipsis included)
  to **`DESC_MAX` = 160**, with a brand tail if it'd fall under **`DESC_MIN` = 110** — Ahrefs'
  "Meta description too long/too short" bounds. Listing pages' and `index.html`'s fixed
  descriptions are written to sit inside the same 110–160 range.
  Changing the format → edit `dailyMeta`, then run `node scripts/backfill-daily-meta.js`
  (re-derives every frozen page's `<head>` meta from its own `<h3>` cards; idempotent)
  followed by the `rebuildSitePages` one-off (refreshes `editions.xml` titles + footer tooltips).
- `homeMeta()` — the **homepage's** `<title>`/description, patched into `index.html` between
  `<!-- home-meta:start/end -->` by `patchHomeMeta` (don't hand-edit inside the markers). **Fixed
  text (owner, 7 Dec 2026):** `HOME_TITLE` = **`जयपुर न्यूज़ हिंदी में | संपादक: मंज़िल सुरोलिया`**,
  `HOME_DESC` = the old fixed 110–160 description.
  - **Why fixed, not the live headline (5–7 Dec experiment, reverted):** Google re-crawls the
    homepage only every few days, so the headline it showed under `site:news.manzill.com` was
    days old — misleading to searchers — and the "जयपुर न्यूज़" keyword moved to the end. Fresh
    stories should rank through their **own** pages (daily pages, `/breaking/…`, `/editor/…`),
    not through a homepage title. Don't make it dynamic again.
  - `og:`/`twitter:` titles stay fixed (brand). Homepage JSON-LD is one `@graph`: `WebSite`
    (`#website`, name जयपुर न्यूज़ + alternateNames — Google's site name and sitelinks),
    `NewsMediaOrganization` (`#organization`, `founder` →) and `Person` मंज़िल सुरोलिया
    (`https://www.manzill.com/#person`, `url` = its profile page
    `https://www.manzill.com/manzill-surolia`, sameAs X / LinkedIn / GitHub — the same author entity
    as www.manzill.com and /editor, see "/editor"). `og:site_name` is
    `SITE_NAME` "जयपुर न्यूज़" everywhere (News, /breaking, /editor; `patchDailyPage` fixes old pages).
  - **Google re-crawls the homepage only every few days.** After a title change, ask the owner to
    use URL inspection → **Request indexing** in Search Console (only possible in its UI). That is
    why `sitemap.xml` gives home, `archive/` and `sitemap/` a `<lastmod>`: the newest edition's
    date (and `/breaking/` the date of `state.json`'s `generated_at`).
- `buildSitemap` (all pages) and `buildNewsSitemap` (only editions ≤ 2 days old).
- `buildRssFeed` (RSS 2.0 headlines from `news.json`, newest-first) and `buildEditionsFeed`
  (RSS 2.0, one item per snapshot). `rfc822` / `editionPubDate` format RFC-822 dates for them.
- `scanEditions()` discovers dated pages by walking `YYYY/MM/DD/` folders.
- `dayNavBlock` — the daily pages' header edition nav (`← पिछला अंक` / `अगला अंक →`),
  wrapped in `<!-- day-nav:start/end -->` markers.
- `patchDailyPage(e, prev, next, footer)` — refreshes the generated strips of an
  already-written (frozen) daily page in one read/write: the day-nav (so the forward arrow
  gains the real next edition once it exists; home is only the latest page's fallback) and
  the site-links footer. It also self-backfills older pages: inserts the `/site-links.css`
  link before `</head>` and empty `site-links` markers before `</body>` when missing. See
  the invariant below.
- `rebuildSitePages(editions, today)` — the full-run tail of `main()`: listing pages,
  `sitemap/`, both XML sitemaps, `editions.xml`, `patchDailyPage` on every daily page and
  `patchHomeFooter`. It never writes a day's news content, so it can be run on its own to
  apply a template change **without overwriting today's noon snapshot** (running the
  whole script after noon would re-snapshot today with the current feed):
  `node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"`
- **Site-wide footer** — `siteLinksBlock(editions, focus, dayTitle)`: a plain-text footer,
  the same on News, /breaking (`render.sitemap_html`) and /editor (`scripts/editor/render.py`
  `footer`) — keep the three in step. Under a faint `--border` rule come **three blocks**
  (owner, 6 Dec 2026), each a small heading (`.section-head h2`, drawn by `/site-links.css` at
  the footer's own .82rem, bold, **no red bar**; its top margin is the gap between blocks) and
  one `<p class="sl-flow">` with **one line per group**: the markup splits groups by a thin `│`
  (`<span class="sl-sep">`) and `/site-links.css` turns each one into a line break. Links within
  a group are split by " · ", glued to the item before with `&nbsp;`; links/labels are `nowrap`.
  1. **साइट मैप** — होम — ताज़ा खबरें · ब्रेकिंग न्यूज़ · संपादकीय · <section archive> · पूरा साइटमैप
     (the same first line on all three) │ `फ़ीड:` (`FEED_LINKS[].short`) │ `सर्च इंजन:`
     (`SITEMAP_FILES`; News only).
  2. **Archive** — named like the header dropdown: **पुराने अंक** (News) / **पुरानी ब्रेकिंग** /
     **पुरानी संपादकीयें**. `<month> — <day> · …`: only the month's **7 newest days**
     (`DAY_LINKS_MAX`, = /breaking's `SITEMAP_DAYS`), newest first, each with an `aria-label`
     date and a `title` "date — headline" │ News also: one group per year (`2026 — नवंबर · …`).
  3. **अस्वीकरण व संपर्क** — /breaking's and /editor's disclaimer line │ /editor's हमारे बारे में ·
     संपर्क · गोपनीयता नीति · उपयोग की शर्तें │ `© <year> जयपुर न्यूज़ · संपादक: X.com/Manzill`
     ("संपादक" → `/editor/`, X.com/Manzill → `CORRECTIONS_URL`; © year = newest edition's year).

  **Contextual like /breaking:** a daily page (and a month page) shows *its own* month's days;
  homepage, year page, archive and sitemap show the latest month (`footerFor` in
  `rebuildSitePages` caches one block per month). Wrapped in `<!-- site-links:start/end -->`; listing pages + `/sitemap/` emit
  it directly, daily pages get it via `patchDailyPage`, `index.html` via `patchHomeFooter`.
  There is intentionally **no संबंधित पेज (related pages)** section anywhere. Churn: a past
  month's pages stop changing; the current month's pages (≤31) change daily as a day is added
  (only until 7 newer days exist);
  every page changes once when a new month appears. **Don't hand-edit inside the markers** —
  edit `siteLinksBlock` / `FEED_LINKS` / `SITEMAP_FILES` and run the `rebuildSitePages` one-off.
- **Web font** — every page loads **Noto Sans Devanagari** from Google Fonts (`FONT_TAGS`:
  two preconnects + the `css2?family=Noto+Sans+Devanagari:wght@400;600;700;800;900` stylesheet,
  the same tags as /breaking): in `index.html`'s `<head>`, in `pageHead`, and inserted into
  frozen daily pages by `patchDailyPage`. Without it, visitors got a system fallback (e.g.
  Nirmala UI on Windows) with different sizes/weights, so the two sites looked different.
- **Page scale** — `PAGE_SCALE_TAG` (between `<!-- page-scale:start/end -->`): a one-line script
  that, on desktop (≥ 1024px with a mouse), sets `zoom` on `<html>` to the window's width ÷ 1600,
  between .8 and 1. Every page therefore lays out 1600px wide, so a 1920px screen at 150% scaling
  looks the same at 100%, 90% and 80% browser zoom: the owner's chosen 80% look (see "Owner's
  design favorites"). Windows 1600px and wider are full size, as before. Zooming in past 100%
  still enlarges the text. Touch screens and no-JS visitors get no zoom. It runs in `<head>`,
  before first paint and on every resize. `pageHead` emits it; `withPageScale` puts it (or its
  newer version) just before `</head>` in frozen daily pages via `patchDailyPage`, and in
  `index.html` via `patchHomeFooter`. Change it in `gen-daily.js` and run the
  `rebuildSitePages` one-off. It is the same script as /breaking's `render.PAGE_SCALE_HTML`
  (`scripts/breaking/render.py`) — change both together.
- `buildSitemapPage` — the HTML sitemap `/sitemap/` (मुख्य पेज incl. /breaking + its archive,
  feeds + XML sitemaps, every year → month → day, newest first, then /breaking's month → day).
  `buildSitemap` (`sitemap.xml`) also lists `/breaking`, `/breaking/archive` and every
  `breaking/YYYY/MM/DD` at their canonical URLs (**with the trailing slash**, like every URL on
  the site — see "/breaking"); `scanBreakingDays()` = `scanEditions(BREAKING_DIR)`. A new /breaking snapshot
  enters `sitemap.xml` on the next full run (the noon job; breaking's own `news-sitemap.xml`
  has it at once). **Story pages** (`scanBreakingStories()`: `breaking/<id>/`, lastmod =
  its `article:modified_time`) are listed too, and on `/sitemap/` under "ब्रेकिंग — खबरें"; a
  dated page whose canonical points at its story page (`breakingSelfCanonical`) is left out of
  `sitemap.xml` (it is still in `/sitemap/` and the dropdown).
- **Header section nav** (owner's design, 6 Dec 2026: "consistency" across all three sections;
  minimum on mobile) — every red header ends with the same row: the section's own **"पुराने …"
  dropdown** of past editions, then links to the other sections in the fixed site order
  जयपुर न्यूज़ → ब्रेकिंग → संपादकीय. The section you are in is named by the brand/label, so it
  has no tab; nothing is `aria-current`. **/breaking and /editor have no "जयपुर न्यूज़" tab**
  (owner, 19 Dec 2026): their breadcrumb title already links home (`section_nav` skips `news`
  unless it is the current section; `sectionNav` in `gen-daily.js` mirrors the rule). On phones
  the breadcrumb is hidden, so there the way home is the footer's "होम".
  - **Title = breadcrumb back to News** (owner, 6 Dec 2026): /breaking's `.bn-label` reads
    **`<a href="/">जयपुर न्यूज़</a> / ब्रेकिंग`** (`render.banner_label`; "ब्रेकिंग" links to
    `/breaking/` on dated and archive pages, plain text on the live page), and /editor's brand is
    the "ज" logo (→ `/editor/`) + `<span class="crumbs"><a href="/">जयपुर न्यूज़</a> /
    <a href="/editor/">संपादकीय</a></span>` (`render.header()`). The links stay white via
    `/site-links.css`; phones hide the breadcrumb like any title text.

  | Section | Dropdown (`select.sec-pick`, `data-src`) | Then |
  |---|---|---|
  | News (`/`, daily, listing, `/sitemap/`) | पुराने अंक — `/archive/editions.json` | ब्रेकिंग · संपादकीय |
  | /breaking (live, dated, archive) | पुरानी ब्रेकिंग — `/breaking/archive/editions.json` | संपादकीय |
  | /editor (all pages) | पुरानी संपादकीयें — `/editor/editions.json` | ब्रेकिंग |

  - **Dropdown:** first option = the label, second = "सभी … →" (the archive page, so it works
    without JS); the editions are appended in the browser by **`/sec-nav.js`** (loaded `defer`
    right after the nav) from `[{url, label}]` JSON, newest first, Hindi dates — so a new day
    never rewrites old pages. Written by: `buildEditionsJson` in `rebuildSitePages` (News, noon
    job), `render.editions_json` in `pipeline.build_archive_index` (/breaking, noon job),
    `editions_json` in `scripts/editor/render.py` (07:00 job). No edition is preselected.
  - **One markup, three copies — keep them identical** (parity is checked in verification):
    `sectionNav(section)` in `gen-daily.js` (inside the daily pages' day-nav markers after
    prev/next, so frozen pages get it via `patchDailyPage`; `headerLinks()` for listing pages +
    `/sitemap/`), hand-copied in `index.html`'s header, and `section_nav(section)` in
    `scripts/breaking/render.py` (/breaking; imported by `scripts/editor/render.py`).
  - **Styles:** only `/site-links.css` (`.sec-nav`, `.sec-tab`, `.sec-pick` with
    `field-sizing: content` so the pill fits its label in Chrome/Edge; not scoped to
    `header.site`, so /breaking's banner uses it; /breaking pages link `/site-links.css`).
    It also sets **one header type scale**: title (brand / /breaking's `.bn-label`) 1.4rem/800,
    everything else (tabs, dropdown, prev/next, /breaking's date) .82rem/700.
  - **/breaking's header is drawn like News' (owner, 6 Dec 2026), CSS only** in
    `/site-links.css`: solid `--brand` red (not style.css's gradient), no letter-spacing, and its
    `.live-chip` (frozen contract markup, text "लाइव" kept for screen readers) shown as the white
    "ज" logo (34px, same as `.brand .logo`). Same look on desktop and phones.
  - **One headline size: 1.1rem (17.6px)**, News' section-title size. /breaking's `h1` and
    in-page `.section-head h2` get it from `/site-links.css` (`.breaking-banner ~ main …`);
    /editor's `.editorial-card h1` in `editor/assets/style.css`. Don't enlarge them again.
  - **Phones (≤ 560px): one row** — "ज" logo + the three items. Title text, `← पिछला / अगला
    अंक →` and /breaking's label and date are hidden (its chip stays, drawn as the "ज" logo). Measured: 58–61px header, no
    horizontal scroll at 360px.
- **`/site-links.css`** is the single source for the footer (`footer.site-links`, mirroring
  /breaking's `footer` + `.section-head` rules), the header section nav and the `/sitemap/` page styles (`.link-card`,
  `.chip`, `.badge-tag`, `.day-grid`, …). Linked from `index.html`'s `<head>`, from
  `pageHead`, and patched into frozen daily pages — so restyling never needs a backfill.
  Colours come from each page's own `:root` tokens (dark mode included).
- **Listing** pages (`archive/`, `YYYY/`, `YYYY/MM/`) carry the `जयपुर न्यूज़ आर्काइव`
  eyebrow label; **daily** pages and `/sitemap/` do not (daily pages use the prev/next nav
  instead).

### ⚠️ Critical invariant: past dated pages are FROZEN

`gen-daily.js` only (re)writes **today's** `YYYY/MM/DD/` page. Older snapshots are frozen
and their **news content cannot be regenerated from data** — there is no historical
`news.json`; each day's news is baked into its HTML. **To change an old snapshot's content
you must edit that file directly (a backfill).** Listing pages (`archive/`, `YYYY/`,
`YYYY/MM/`), `sitemap/`, both XML sitemaps and the homepage footer *are* rebuilt from disk on
every full run, so template changes to them apply automatically.

**Exceptions — generated strips inside frozen pages**, re-derived and re-patched on every
full run by `patchDailyPage` (news content is never touched):
- the header edition-nav strip (between `<!-- day-nav:start/end -->`, incl. the section nav) — this is how a page's
  `अगला अंक →` starts as home and later points to the real next edition. Pages predating
  this feature lack the markers and are skipped; they'd need a one-time backfill (markers +
  nav + `.day-nav`/`.nav-link` CSS).
- the site-wide footer (between `<!-- site-links:start/end -->`), the `/site-links.css`
  `<link>`, the web-font `FONT_TAGS` and the page-scale script (`<!-- page-scale:start/end -->`)
  in `<head>` — all inserted automatically if missing, so no manual backfill.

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

## /breaking — live breaking page (Python pipeline)

Moved from the Manzill repo (`www.manzill.com/breaking`) in Dec 2026 with its code, tests,
state and 132 dated pages (from 2026/07/21); every `www.manzill.com/breaking…` URL in the
frozen output and in `state.json` was rewritten to `news.manzill.com/breaking…`. Old URLs on
www.manzill.com are noindex redirect stubs (Manzill repo), so nothing there needs maintaining.

- **Layout is fixed by the package:** `scripts/breaking/config.py` derives `ROOT` (repo root),
  `BREAKING_DIR = ROOT/breaking`, `STATE_PATH = scripts/breaking/data/state.json`. `SITE` is
  `https://news.manzill.com`; every absolute URL comes from it. **Every URL ends in `/`**
  (`/breaking/`, `/breaking/archive/`, `/breaking/YYYY/MM/DD/`) — tests pin that shape.
  **Why (7 Dec 2026):** until then they had no slash; GitHub Pages 301s a folder URL without its
  slash, so every canonical, sitemap `<loc>`, feed link and internal link was a redirect and
  Google indexed **no** /breaking page (0 impressions; Ahrefs: 136 "3XX redirect" issues,
  health 100 → 58; Search Console "Page with redirect"). `render.normalize_breaking_urls`,
  called last in `ensure_shared_blocks`, rewrites any slash-less /breaking URL in an attribute
  or element (not `rss.xml`/`og.png`), so frozen pages heal on `--refresh-pages`. The archive's
  day cards are followed links (`rel=""`, they were `nofollow`). Old `www.manzill.com/breaking…`
  stubs (Manzill repo) should point at the slash URLs.
- **Twice a day** (11:30 + 18:30 IST; hourly until 16 Dec 2026, see "How it updates") —
  `scripts/build_breaking.py` ← `breaking.yml` (crons `0 6 * * *` and `0 13 * * *`, started on
  time by the timer; also on a push to `main` that changes the generator). Fetches the Jaipur feeds in `data/feeds.json`, asks Groq to pick the
  story that most badly indicts government/police/administration and write it in Hindi,
  **validates every generated claim against its cited sources**, and commits
  `breaking/index.html` + `rss.xml` + `news-sitemap.xml` + `og.png` + `state.json`
  (`git add -A breaking scripts/breaking/data/state.json` only). A run that finds nothing usable
  is a success: it refreshes the `अंतिम जाँच` stamp and keeps the published story.
  - **Groq keys:** repository secrets **`NEWSBREAKING1`, `NEWSBREAKING2`, `NEWSBREAKING3`**,
    mapped onto the `GROQ_API_KEY`, `_2`, `_3` env names the code reads (third = reserve, used
    only when both others fail). Optional repo variable `GROQ_MODEL`. A `keys` job skips the run
    (green, no issue) while `NEWSBREAKING1` is unset.
  - **Models** (`config.WRITER_MODELS` / `EDITOR_MODELS`): `openai/gpt-oss-120b` →
    `openai/gpt-oss-20b` → `qwen/qwen3.8-27b`, intersected with Groq's live `/models` list (cached
    in `state.json` `models`). Dec 2026: `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` were
    no longer listed (retired) and were dropped. `MODEL_EXCLUDE` keeps the "nothing preferred is
    live" fallback off speech/guard/vision models and Arabic-only `allam` (alphabetically first).
  - **Editor pass failures (19 Dec 2026).** From 13 Dec `gpt-oss-120b` answered the editor pass
    with `400 json_validate_failed` (empty `failed_generation`) in ~29 of 34 runs; the client then
    gave up and the keyword heuristic (`pipeline._heuristic`) picked every lead — so a police
    arrest of a Mumbai shooter led two days. Now: a generation failure moves to the next model of
    the chain (Groq meters each model separately), and the last model gets one try without JSON
    mode (`groqclient._triage`); `EDITOR_MAX_TOKENS` 2400 (was 1600; `MAX_CANDIDATES` 44 → 33 pays
    for it); `groups` lists only same-incident indices. **To check a run:** its log should say
    `editor: #N [beat/sev] …`, not `falling back to the heuristic pick`.
  - **The fallback holds the prompt's rule 1 in code:** `score.is_enforcement_success` bars a
    police/ATS/AGTF/SOG arrest with no accountability vocabulary (`barred` → "police success";
    ACB bribery arrests, custodial deaths, lathi-charges and protests still lead); `"हिरासत"` no
    longer scores `state_excess` by itself (routine remand); a running story judged not trending
    is excluded from the heuristic pick, as from the recheck.
  - Opens one issue "/breaking is stuck on one story" (`check_breaking_health.py`, closed when the
    page moves on) and one "/breaking is frozen — the update workflow is failing" (re-commented).
- **Story pages — `breaking/<story_id>/`**, e.g. `/breaking/44bdde3064b7/` (7 Dec 2026; the pages
  Google can rank). **No `story/` in the URL** (owner, 7 Dec 2026): the id (6–40 hex, `config.STORY_ID_RE`,
  `config.is_story_slug`) sits right under `/breaking/` and can't clash with `archive/` or a year
  folder. The first two pages lived at `/breaking/story/<id>/` for a day; those folders now hold
  noindex meta-refresh stubs (scanners skip them: `story` isn't hex), and
  `render.normalize_breaking_urls` rewrites any old `/breaking/story/<id>/` link it meets. Every
  story that leads gets its own permanent page **the hour it first leads**; before, a story got a
  lasting URL only at the noon snapshot (which GitHub often runs hours late), and ~2 of the ~3
  stories a day never got one. Facebook/YouTube win on fresh news because every post is a
  permanent URL from minute one; this does the same.
  - **Identity:** `lead.story_id` + `lead.story_started_at` (`pipeline.build_lead`): a new story
    takes its cluster id; a continuation keeps the previous `story_id` (the cluster `id` drifts as
    the cluster changes); a retired story that comes back (`store.recover_arc`, from
    `story_log`, which logs both fields) goes on on its old page. A lead from before story pages
    gets `story_id = id` (`store.ensure_story_identity`). `config.STORY_ID_RE` guards the path.
  - **Writes:** `Runner.write_story_page` on every publish (the timeline grows while it leads;
    og:image `/breaking/og.png?v=<id>`), and once more at the rollover with `replaced_at`
    ("… तक जयपुर ब्रेकिंग की मुख्य खबर रही" note, og:image = `config.DEFAULT_OG_IMAGE`, because
    `breaking/og.png` is overwritten and a 300 KB copy per story would bloat the repo). Render
    `mode="story"`: NewsArticle, `datePublished` = story start, no refresh, contract-checked;
    title `<headline> | ब्रेकिंग, 7 दिसंबर 2026` (dated from the story's start, ≤ 60; since 17 Dec 2026 — two stories on the same event, 7 and 9 Dec, clipped to one identical title and failed the SEO guard). The live page links it
    ("स्थायी लिंक"); `RENDER_VERSION` 16 (22 Dec 2026: nothing before `<html>`, see below).
  - **Noon snapshots from 7 Dec 2026 on** (`run_snapshot` renders them with `link_story`) point their canonical
    + og:url at the story page and carry "पूरा घटनाक्रम" → it (same story, so no duplicate
    content; `check_seo.py` counts duplicate titles only on self-canonical pages). The older
    dated pages are unchanged and stay their own canonical.
  - **Discovery:** `syndicate.scan_entries` = story pages + self-canonical dated pages, used by
    `rss.xml`, `news-sitemap.xml`, the archive index and संबंधित खबरें; `scan_archive` (every
    dated page) still feeds the footer and the dropdown. `breaking.yml`'s IndexNow step sends
    `/breaking/` + the story page; `sitemap.xml` lists every story page (see the generator).
  - `--refresh-pages` also refreshes story pages (`refresh_story_pages`); `check_breaking_page.py
    --all` checks them in `story` mode. Tests: `scripts/breaking/tests/test_story_pages.py`.
- **Daily** — `scripts/build_breaking_archive.py` ← `breaking-archive.yml` (`30 6 * * *` = noon
  IST). Freezes the live page as `breaking/YYYY/MM/DD/index.html` (rendered from `state.json`,
  with its own canonical/NewsArticle markup) + copies `og.png`, rebuilds `breaking/archive/`,
  `rss.xml`, `news-sitemap.xml`, and refreshes the anchored blocks on every dated page. Both
  breaking workflows share the `breaking` concurrency group and rebase-retry their push; they
  only write under `breaking/` + `state.json`, so they never conflict with the Node jobs.
- **Never hand-edit `breaking/index.html`** — change `scripts/breaking/templates/page.html` and
  bump `RENDER_VERSION` in `config.py`. **`templates/style.css` is a frozen contract**: every
  published page carries it byte-for-byte and `check_breaking_page.py --all` holds them to it,
  so new rules would fail ~130 pages; reuse existing classes / inline styles instead.
- **A page starts `<!DOCTYPE html>` then `<html lang="hi">`: no comment before `<html>`, and a
  template names each `{{SLOT}}` once** (22 Dec 2026). `render.fill()` replaces a token wherever
  it appears, comments included. `page.html` used to open with a maintainer comment whose
  sentence named `{{STYLE}}`, so 188 pages (live, story, dated) carried the whole stylesheet
  twice: 14.5 KB of comment ahead of `<meta charset>` (at byte 14,611; HTML wants it in the first
  1,024), the title and the `og:` tags, and 24% more HTML per page (2.7 MB in the repo). The
  owner saw it in view-source. No ranking harm (comments are skipped), but template notes now
  live in `render.py`'s docstring. `render.drop_preamble`, first in `ensure_shared_blocks`,
  removes such a comment from a published page on `--refresh-pages`. Guards: the contract
  (`contract.charset_is_early`), `check_seo.py`, and `PageStartTest` in `test_render.py`.
- **Frozen dated pages** (`breaking/YYYY/MM/DD/`): only four anchored blocks are ever rewritten
  (by the daily job or `build_breaking_archive.py --refresh-pages`): `<!--RELATED-->`
  (संबंधित खबरें, same-topic days; topics in `topics.py`, hand labels in `data/topics.json`,
  which are authoritative), `<!--SITEMAP-->` (the whole footer, `render.sitemap_html`, the same
  three headed blocks as News — साइट मैप: pages │ फ़ीड · पुरानी ब्रेकिंग: the month's 7 newest
  days · अस्वीकरण व संपर्क: disclaimer │ © · संपादक: X.com/Manzill),
  `<!--PAGESCALE-->` and `<!--SECNAV-->` (the header section nav, last in the red banner, plus
  the `/site-links.css` link; `render.ensure_header`, added to older pages automatically, and
  it drops the banner's old पुरालेख/संपादकीय pills). The oldest 13 (07/21–08/02) predate the generator and get a reduced
  "legacy" contract check. The archive index is built from the pages on disk
  (`syndicate.scan_archive`). Old `og.png` images still show the old `manzill.com/breaking` text.
- **Titles and descriptions** (`render.page_title` / `page_description`): the **live page's are
  fixed** (7 Dec 2026): `LIVE_TITLE` = exactly **`जयपुर ब्रेकिंग न्यूज़`** (owner, 7 Dec 2026 —
  nothing appended; a test pins the string, don't change it again) and
  `LIVE_DESCRIPTION` — Google re-crawls it far less often than hourly, so a headline title was
  always a stale story in search. Dated pages: `<headline> | ब्रेकिंग, 6 दिसंबर 2026` (the date
  keeps a story that led several days from giving those pages one title), ≤ `TITLE_MAX` = **60**
  code points (was 75: Ahrefs flagged 135 + 106 long titles), headline word-clipped with "…" by
  `clip_words`, which never ends on a dangling `के/की/में/और…` (`DANGLING_WORDS`); description
  110–160 (headline-led when short, then a section tail). `render.ensure_identity`, run by
  `ensure_shared_blocks`, re-derives the banner breadcrumb, `<title>`, description and their
  og:/twitter: copies on every published page (frozen dated pages included) from the page's own
  `<h1>`, canonical URL and description — so changing the format needs only the
  `--refresh-pages` run (it settles on the 2nd run, as related cards read the new descriptions).
- **Editorial rules enforced in code — do not relax them:** `validate.py` drops any claim whose
  numbers are not in its cited sources and any uncited fact, and rejects the whole response if
  an allegation lacks an attributing phrase. The publication date's own numbers (day, month,
  year) support a claim **only where the claim uses them as a date** (`validate._as_date`: a
  numeric date whose parts are all in the calendar, a 4-digit year, a day beside a month name or
  तारीख/तिथि) — otherwise on 7 Dec "7 अधिकारी … 12 करोड़" passed as "supported".
  `score.barred` keeps promotional, entertainment and out-of-state stories from leading.
  **Out-of-state (7 Dec 2026, a Mathura story led the page):** `_OTHER_STATES` lists every
  state/UT and its major cities in Hindi + English (`_OTHER_STATES_EXACT` = whole-word असम /
  गोवा / केरल; `_NOT_A_PLACE` = आगरा रोड, बंगाल की खाड़ी…); a Rajasthan word makes a cluster
  local only where it names the place, not people's origin (`_ORIGIN_RE`: "राजस्थान (और X) से
  आए", "के रहने वाले", "निवासी", "राजस्थानी…"). The editor prompt says the same (rule 3), and
  `pipeline._retire_out_of_state_lead` demotes a *running* lead that the widened bar now catches
  to `general`, so it yields at the next run instead of riding the continuation path. The fixer (`agents.Fixer`) repairs flagged sentences;
  the repaired draft is re-validated in full. Whether the running story keeps the page is the
  AI's trending yes/no (`trendingnewscheck.decide`), overridden only after `LEAD_HARD_HOURS`
  with nothing new; there is deliberately no fixed age cap and no "lead with general news" step.
  Optional AI calls check `Runner.can_call()` against `RUN_DEADLINE_SECONDS`. Regression corpus:
  `scripts/breaking/tests/fixtures/rejections/`. Copy is fully Devanagari (outlet names aside).
- **OG card** (`ogcard.py`): headless Chromium (`_find_chrome`: `$CHROME`, `/opt/pw-browsers`,
  then `google-chrome`/`chromium` on PATH) + a Devanagari font (CI installs `fonts-noto-core`);
  any failure skips the card, never the run.
- **Local:** `cd scripts && python -m unittest discover -s breaking/tests -t .` ·
  `python scripts/build_breaking.py --offline --out /tmp/preview` (fixture feeds + fixture Groq,
  no network/key) · `python scripts/check_breaking_page.py --all` ·
  `python scripts/build_breaking_archive.py --refresh-pages` (must be a no-op on re-run) ·
  `python scripts/check_breaking_health.py` ("why is the same news showing?"). Most sandboxes
  can't reach news.google.com / api.groq.com; prove the network path with a `workflow_dispatch`
  run of `breaking.yml` with `dry_run: true` (builds for real, commits nothing, uploads an artifact).

## /editor — daily Jaipur editorial (Python pipeline)

Moved from `editor.manzill.com` (repo manzill-surolia/Editorial, Jekyll) in Dec 2026 with all
posts from 2026-05-26. The old domain serves redirect stubs (`/2026-12-05/` →
`news.manzill.com/editor/20261205/`) until the owner deletes that repo.

- **URLs** (trailing slash): `/editor/` (latest), **`/editor/YYYYMMDD/`** (compact date, e.g.
  `/editor/20261205/`), `/editor/archive/`, `/editor/about|contact|privacy|terms/`, feeds
  `/editor/rss.xml` + `/editor/feed.xml` (Atom), `/editor/news-sitemap.xml` (today + yesterday).
- **Sources are the truth; `editor/` is generated.** Never hand-edit `editor/`: change
  `scripts/editor/_editorials/YYYY/MM/YYYY-MM-DD.md` (a post) or `scripts/editor/pages/*.md`, or
  `scripts/editor/render.py` (markup) / `editor/assets/style.css` (look), then
  `python scripts/build_editor.py --render-only` (stdlib only; writes only changed files; a re-run
  is a no-op). Unlike the News daily pages, **every** editor page is re-rendered from its source, so
  template changes need no backfill. The sources folder starts with `_` on purpose: GitHub Pages
  runs Jekyll over this repo and Jekyll skips `_` folders, so the `.md` files are never published.
- `render.py` has a tiny Markdown renderer (headings, paragraphs, `*` lists, bold/italic, links,
  kramdown-style smart quotes); its output matched the old Jekyll site's text for every post.
  Section name `TITLE` = **`जयपुर न्यूज़ / संपादकीय`** (owner, 6 Dec 2026; was "जयपुर संपादकीय").
  Post titles `<headline> | जयपुर न्यूज़ / संपादकीय` (≤ `TITLE_MAX` = 60 code points, headline
  word-clipped by /breaking's `render.clip_words`, no dangling word),
  home `आज का संपादकीय | …`, archive/static pages `<page> | …`; every description goes through
  `seo_description` (110–160, section tail when short). og:site_name / JSON-LD publisher are
  `SITE_NAME` "जयपुर न्यूज़"; `news-sitemap.xml`'s `<news:name>` is `PUBLICATION`, the same as News.
- **Author identity (E-E-A-T) — one author entity across the owner's sites:** each post's
  NewsArticle `author` is `author_ld()`: the Person `https://www.manzill.com/#person` (`PERSON_ID`,
  the same `@id` as the News homepage JSON-LD and every www.manzill.com page) whose `url` is
  `PROFILE_URL` = `https://www.manzill.com/manzill-surolia`, the **one** ProfilePage (it lives in
  the Manzill repo; its AGENTS.md rule is "one author entity"), `sameAs` LinkedIn / GitHub / X.
  So every editorial is tied to the author on the long-established domain. Don't add a second
  ProfilePage here. `/editor/about/` links the profile visibly (author bio, `pages/about.md`).
  www.manzill.com's homepage and profile JSON-LD already list `https://news.manzill.com/` in the
  Person's `sameAs` (no visible link there, by the owner's choice).
- Shared with the News site: `/site-links.css` footer markup (साइट मैप, month's 7 newest days),
  the header section nav (`section_nav("editor")`: the "पुरानी संपादकीयें" dropdown, filled by
  `/sec-nav.js` from `editor/editions.json`, then जयपुर न्यूज़ · ब्रेकिंग) and the page-scale script
  (both imported from `scripts/breaking/render.py`).
- **Daily** — `editor.yml` (cron `30 1 * * *` = 07:00 IST; dispatch inputs `date`, `force`,
  `render_only`; a push touching `scripts/editor/**` re-renders without an AI call).
  - **No backup crons** (16 Dec 2026; there were three, 08:43, 10:53 and 13:41 IST): the timer
    starts the 07:00 run on time, and the safety net below retries at 11:30, 18:30 and 19:00 IST.
  - **Safety net (7 Dec 2026, after 2, 6 and 7 Dec had no editorial):** `breaking.yml` and
    `fetch-news.yml` end with `scripts/editor/kick_if_missing.sh`, which starts `editor.yml` by
    `workflow_dispatch` (allowed with `GITHUB_TOKEN`; both workflows have `actions: write`) when,
    after 07:05 IST, the day's `.md` is still missing — unless an `editor.yml` run (not a push
    re-render) started in the last 100 minutes, or 4 already ran today. Warn-only.
  - Runs
  `build_editor.py` → `generate_editorial.main` (fetch Jaipur RSS, Gemini key 1 → key 2; no Groq fallback, by the owner's choice),
  each key trying the model chain `GEMINI_MODEL` (repo variable, if set) → `gemini-flash-latest`
  → `gemini-flash-lite-latest` (Google's two auto-updating aliases) → the `DISCOVERED_MODELS` = 3
  newest plain text flash models the key lists (`_newest_flash`: `gemini-<ver>-flash[-lite]`, e.g.
  3.8 / 3.7 / 3.6; no preview/image/tts). **No fixed model names:** by 7 Dec 2026 the whole 2.5
  generation answered 404 while still listed, and the alias was overloaded all day. A model that
  is gone (404, then skipped for the other key too) or busy (503 overloaded, 429 quota, timeout —
  after `MAX_ATTEMPTS` = 2 tries) gives way to the next model with the same key; any other error
  (a bad key) moves to the next key. Each request is capped at
  `REQUEST_TIMEOUT` = 120 s with the client's own retries off, and no request starts past
  `RUN_BUDGET` = 18 min (`editor.yml` `timeout-minutes: 25`). **Why:** `gemini-2.5-flash`, the old
  fixed model, was shut down on 1 Dec 2026 (6 Dec's run: 404 on both keys); on 7 Dec
  `gemini-flash-latest` answered 503, one request hung 10 min on the client's 600 s default, and the
  15-minute job was cancelled before the backup model was tried. When every model 404s, the log
  prints the flash models the key can call — set one as `GEMINI_MODEL`.
  then renders; commits `editor/` + `scripts/editor/_editorials/` with a rebase-retry push.
  **Secrets:** `GEMINI_API_KEY` and `GEMINI_API_KEY_2` (both set; either alone is enough). The job
  fails red when neither is set, or when both keys fail that day. Optional variable `GEMINI_MODEL`.
- **News integration** (`gen-daily.js`): `EDITOR_DIR`/`scanEditorDays()`; `/editor/` in the footer's
  first group, `/editor/rss.xml` in `FEED_LINKS`, `/editor/news-sitemap.xml` in `SITEMAP_FILES` +
  `robots.txt`; `sitemap.xml` and `/sitemap/` list every editor page. A new editorial enters them at
  the next full run (the noon job).
- **Local:** `cd scripts && python -m unittest discover -s editor/tests -t .` (the AI-chain tests
  need `pip install -r scripts/editor/requirements.txt`; `seo-checks.yml` runs them on every PR) ·
  `python scripts/build_editor.py --render-only` · `python scripts/build_editor.py --dry-run`
  (needs a key + `pip install -r scripts/editor/requirements.txt`).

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

## SEO guard — `scripts/check_seo.py` + IndexNow

Added 7 Dec 2026 after the /breaking redirect bug went unnoticed for months. **Run it after any
change to a generator, template or URL:** `python scripts/check_seo.py` (stdlib, ~1 s, reads
files on disk). It fails on: a title over 60 code points or a duplicate title (among
self-canonical pages: a noon snapshot that points at its story page shares its title); a description
outside 110–160; a canonical that is missing, off-site, slash-less, dead or a chain; `og:url` ≠
canonical; JSON-LD that does not parse; `<meta charset>` not within the page's first 1,024 bytes
(something sits before `<html>`; see "/breaking"); an internal `<a href>` that redirects (folder without
`/`), is dead, or is `nofollow`; a sitemap `<loc>` / feed link that redirects, is dead or is not
the page's canonical; a robots.txt sitemap that is missing. `noindex` pages and `backup/` are
skipped. Proof it works: on the pre-fix `main` it reports 2,990 problems (2,287 redirecting
links, 260 long titles, 139 redirecting sitemap URLs, 137 redirecting canonicals, 135 nofollow).
- **Where it runs:** `seo-checks.yml` on every PR (blocking), and the last step of
  `daily-snapshot.yml` (never blocks publishing: opens one issue **"SEO check failing"**,
  comments daily while red, closes it when green). **Fix the generator, then regenerate** —
  never hand-edit generated pages.
- **IndexNow** (`scripts/indexnow.js`, key file at the root): Bing, Yandex, Seznam and Naver get
  new pages the moment they are pushed. Warn-only (always exits 0). Called after the push by
  `breaking.yml` (`/breaking/`, only when `state.json`'s `generated_at` moved = a new story),
  `breaking-archive.yml` (the new dated page + archive), `editor.yml` (the new post + /editor/ +
  archive; nothing on a re-render) and `daily-snapshot.yml` (home, archive + pages the commit
  added). Google does not use IndexNow — it reads the sitemaps; Search Console is manual.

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

## Owner's design favorites

Design choices the owner has asked to keep across **all** their sites (this repo,
`manzill-surolia/Manzill`, `manzill-surolia/Compliance`). Follow them on any new page, and don't
undo them.

- **Same look at 80%, 90% and 100% browser zoom.** The owner disliked their sites showing
  different font sizes and layouts on different systems (Windows display scaling, screen
  resolution and browser zoom all change the window's CSS width). So on desktop (≥ 1024px with a
  mouse) every page is drawn at **window width ÷ D**, clamped, and set before first paint and on
  every resize. The page then always lays out D px wide. Here it is `PAGE_SCALE_TAG` (above).
  - **The owner picks which zoom's look each site keeps**, judged on their own screen (1920px at
    150% scaling: 1280 / 1422 / 1600px wide at 100 / 90 / 80%):

    | Site | Look kept | D | Clamp |
    |---|---|---|---|
    | www.manzill.com cyber-security pages | 90% | 1778 | .72–1 |
    | news.manzill.com/breaking (this repo) | 80% | 1600 | .8–1 |
    | news.manzill.com (this repo) | 80% | 1600 | .8–1 |
    | compliance.manzill.com | 90% | 1673 | .765–1 |

  - **Always:**
    - the floor (the 100% value) means zooming in past 100% still enlarges text;
    - the ceiling of 1 means big monitors are never drawn larger than designed;
    - touch screens are left alone, and without JavaScript the page is unzoomed.
  - **Verify** with Playwright emulating that screen: viewport 1280/z, DPR 1.5·z for
    z = 1, .9, .8. Text size and positions in device px must match the chosen look within 1%.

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
