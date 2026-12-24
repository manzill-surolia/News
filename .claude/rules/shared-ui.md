---
paths:
  - "index.html"
  - "site-links.css"
  - "sec-nav.js"
  - "scripts/gen-daily.js"
  - "scripts/breaking/render.py"
  - "scripts/breaking/templates/**"
  - "scripts/editor/render.py"
  - "editor/assets/**"
---

# Shared UI: footer, header section nav, web font, page scale, design favorites

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.


Parts of `scripts/gen-daily.js` that News, /breaking and /editor share — keep all three in step.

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
