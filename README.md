# जयपुर न्यूज़ (Jaipur News)

A static, auto-updating Hindi news site for Jaipur: **https://news.manzill.com**

It runs on GitHub Pages, with no server, no framework and no build tool. Small Node and Python
scripts write HTML, JSON and XML files, scheduled GitHub Actions commit them to `main`, and every
push to `main` deploys.

## The three sections

| Section | URL | What it is | Generator |
|---|---|---|---|
| **जयपुर न्यूज़** (News) | [`/`](https://news.manzill.com/) | Live headlines in six sections (जयपुर, भारत, विश्व, खेल, व्यापार, मनोरंजन), plus a permanent noon (12 बजे) edition for every day | Node: `scripts/fetch-news.js` + `scripts/gen-daily.js` |
| **ब्रेकिंग** | [`/breaking/`](https://news.manzill.com/breaking/) | The Jaipur story that most holds the government, police or administration to account. Every generated claim is checked against its cited sources. Each lead story gets its own permanent page. | Python + Groq: `scripts/breaking/` |
| **संपादकीय** | [`/editor/`](https://news.manzill.com/editor/) | A daily Jaipur editorial | Python + Gemini: `scripts/editor/` |

All three share one look: the same red header with a "पुराने …" dropdown of past editions, the
same site-wide footer (`site-links.css`) and the same fonts.

## How it updates

All times are IST.

| Time | Workflow | What it does |
|---|---|---|
| 07:00 | `editor.yml` | Writes and publishes the day's editorial |
| 11:30 | `breaking.yml` | Refreshes /breaking |
| 12:00 | `daily-snapshot.yml` | Fetches the news, freezes today's edition, rebuilds archives, sitemaps and feeds |
| 12:00 | `breaking-archive.yml` | Freezes today's /breaking page |
| 18:30 | `breaking.yml` | Refreshes /breaking |
| 19:00 | `fetch-news.yml` | Evening news refresh |

- **On-time starts:** GitHub often skips or delays scheduled runs, so a Cloudflare Worker
  (`news-timer`, code in `scripts/timer/`) starts each workflow on time. The GitHub crons stay
  as a fallback, and the workflows make sure the two never double up.
- **Commits only on change:** each push triggers a Pages build, so a job commits only when
  something actually changed.
- **Between deploys:** the homepage re-reads `news.json` every 5 minutes in the browser.
- **Health checks:** if /breaking gets stuck, the SEO check fails, or the timer stops, a
  workflow opens a GitHub issue and closes it again once things recover.

## Repository layout

```
index.html                 Live homepage (reads news.json in the browser)
news.json                  Current headlines
YYYY/MM/DD/                Frozen daily editions (e.g. 2026/12/18/)
YYYY/, YYYY/MM/, archive/  Year, month and "all editions" listing pages
sitemap/                   HTML sitemap of the whole site
breaking/                  /breaking: live page, story pages, dated snapshots, archive, feeds
editor/                    /editor: latest editorial, YYYYMMDD/ posts, archive, static pages, feeds
site-links.css, sec-nav.js Shared footer/header styles and the "पुराने …" dropdown script
scripts/                   All generators, checks and tests (see below)
.github/workflows/         Scheduled jobs and PR checks
backup/                    Old static HTML, not used by the site
```

Inside `scripts/`:

| Path | Purpose |
|---|---|
| `fetch-news.js` | RSS feeds → `news.json` (deduplicates, drops marketplace listings, keeps old items if a source fails) |
| `gen-daily.js` | Daily edition, listing pages, sitemaps, RSS feeds, footer |
| `breaking/`, `build_breaking.py`, `build_breaking_archive.py` | The /breaking pipeline and its CLIs |
| `editor/`, `build_editor.py` | The /editor pipeline. Editorial sources are Markdown in `editor/_editorials/YYYY/MM/` |
| `check_seo.py` | SEO check over every page, sitemap and feed |
| `indexnow.js` | Notifies Bing/Yandex of new pages |
| `timer/` | The Cloudflare Worker that starts workflows on time |

## Feeds and sitemaps

| | News | /breaking | /editor |
|---|---|---|---|
| RSS | [`/feed.xml`](https://news.manzill.com/feed.xml) (headlines), [`/editions.xml`](https://news.manzill.com/editions.xml) (daily editions) | [`/breaking/rss.xml`](https://news.manzill.com/breaking/rss.xml) | [`/editor/rss.xml`](https://news.manzill.com/editor/rss.xml), [`/editor/feed.xml`](https://news.manzill.com/editor/feed.xml) (Atom) |
| News sitemap | [`/news-sitemap.xml`](https://news.manzill.com/news-sitemap.xml) | [`/breaking/news-sitemap.xml`](https://news.manzill.com/breaking/news-sitemap.xml) | [`/editor/news-sitemap.xml`](https://news.manzill.com/editor/news-sitemap.xml) |

The full sitemap [`/sitemap.xml`](https://news.manzill.com/sitemap.xml) and the HTML sitemap
[`/sitemap/`](https://news.manzill.com/sitemap/) cover all three sections. `robots.txt` lists
every XML sitemap.

## Run it locally

Needs **Node 20** and **Python 3.11+**. Most sandboxes cannot reach the news feeds or the AI
APIs, so the offline and render-only modes below are the usual way to preview.

**News**

```bash
npm install --no-save fast-xml-parser@4
```

```bash
node scripts/fetch-news.js
```

```bash
node scripts/gen-daily.js
```

> `gen-daily.js` re-snapshots **today's** edition with the current feed. To apply a template
> change without touching today's edition, rebuild only the generated pages:
>
> ```bash
> node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"
> ```

**/breaking** (standard library only; offline mode uses fixture feeds and a fixture AI)

```bash
python scripts/build_breaking.py --offline --out /tmp/preview
```

```bash
cd scripts && python -m unittest discover -s breaking/tests -t .
```

**/editor**

```bash
python scripts/build_editor.py --render-only
```

```bash
pip install -r scripts/editor/requirements.txt
```

```bash
cd scripts && python -m unittest discover -s editor/tests -t .
```

**Checks** (the same ones the PR workflows run)

```bash
python scripts/check_seo.py
```

```bash
python scripts/check_breaking_page.py --all
```

```bash
node --test scripts/timer/plan.test.mjs
```

## Configuration

Set in GitHub → **Settings → Secrets and variables → Actions**:

| Name | Kind | Used by |
|---|---|---|
| `NEWSBREAKING1`, `NEWSBREAKING2`, `NEWSBREAKING3` | Secret | /breaking (Groq API keys; the third is a reserve) |
| `GEMINI_API_KEY`, `GEMINI_API_KEY_2` | Secret | /editor (either one is enough) |
| `GROQ_MODEL` | Variable (optional) | Pins the /breaking model |
| `GEMINI_MODEL` | Variable (optional) | Pins the /editor model |

The timer's GitHub token (`GH_TOKEN`) is stored in the Cloudflare Worker's settings, not in this
repo.

## Ground rules

- **Past daily editions are frozen.** There is no historical `news.json`, so each day's news
  exists only in its `YYYY/MM/DD/index.html`. Only the generated strips inside them (header nav,
  footer) are refreshed automatically.
- **Don't hand-edit generated output.** Change the generator or template, then regenerate:
  `gen-daily.js` for News, `scripts/breaking/templates/` for /breaking, and the Markdown sources
  or `scripts/editor/render.py` for /editor.
- **Run `python scripts/check_seo.py`** after any change to a generator, template or URL.

## More detail

[`CLAUDE.md`](CLAUDE.md) has the full architecture notes: data model, page generation, the frozen
page rules, the /breaking editorial rules, SEO decisions and their history.

## License

[MIT](LICENSE) © 2026 Manzill Surolia
