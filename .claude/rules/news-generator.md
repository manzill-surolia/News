---
paths:
  - "scripts/gen-daily.js"
  - "scripts/fetch-news.js"
  - "scripts/backfill-daily-meta.js"
  - "index.html"
  - "news.json"
  - "20[0-9][0-9]/**"
  - "archive/**"
  - "sitemap/**"
  - "sitemap.xml"
  - "news-sitemap.xml"
  - "feed.xml"
  - "editions.xml"
---

# News generator (`gen-daily.js`, `fetch-news.js`, homepage)

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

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


## Homepage (from "How it updates")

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
- **Shared UI** (site-wide footer, web font, page scale, header section nav, `/site-links.css`) → `.claude/rules/shared-ui.md`.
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
