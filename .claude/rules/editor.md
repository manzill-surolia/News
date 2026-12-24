---
paths:
  - "scripts/editor/**"
  - "scripts/build_editor.py"
  - "editor/**"
  - ".github/workflows/editor.yml"
---

# /editor

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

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
