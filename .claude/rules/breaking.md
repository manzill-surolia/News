---
paths:
  - "scripts/breaking/**"
  - "scripts/build_breaking.py"
  - "scripts/build_breaking_archive.py"
  - "scripts/check_breaking_page.py"
  - "scripts/check_breaking_health.py"
  - "breaking/**"
  - ".github/workflows/breaking*.yml"
---

# /breaking

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

## /breaking — live breaking page (Python pipeline)

Moved from the Manzill repo (`www.manzill.com/breaking`) in Dec 2026 with its code, tests,
state and 132 dated pages (from 21 Jul 2026); every `www.manzill.com/breaking…` URL in the
frozen output and in `state.json` was rewritten to `news.manzill.com/breaking…`. Old URLs on
www.manzill.com are noindex redirect stubs (Manzill repo), so nothing there needs maintaining.

- **Layout is fixed by the package:** `scripts/breaking/config.py` derives `ROOT` (repo root),
  `BREAKING_DIR = ROOT/breaking`, `STATE_PATH = scripts/breaking/data/state.json`. `SITE` is
  `https://news.manzill.com`; every absolute URL comes from it. **Every URL ends in `/`**
  (`/breaking/`, `/breaking/archive/`, `/breaking/YYYYMMDD/`) — tests pin that shape.
  **Why (7 Dec 2026):** until then they had no slash; GitHub Pages 301s a folder URL without its
  slash, so every canonical, sitemap `<loc>`, feed link and internal link was a redirect and
  Google indexed **no** /breaking page (0 impressions; Ahrefs: 136 "3XX redirect" issues,
  health 100 → 58; Search Console "Page with redirect"). `render.normalize_breaking_urls`,
  called last in `ensure_shared_blocks`, rewrites any slash-less /breaking URL in an attribute
  or element (not `rss.xml`/`og.png`), so frozen pages heal on `--refresh-pages`. The archive's
  day cards are followed links (`rel=""`, they were `nofollow`). Old `www.manzill.com/breaking…`
  stubs (Manzill repo) should point at the slash URLs.
- **One story a day** (owner, 25 Dec 2026): the 11:30 IST run picks it, so it is live by noon; 18:30
  is a retry that steps aside when 11:30 succeeded (`keys` job). `store.day_taken` (a story began
  today, IST) sends any further run straight to `continue_lead`: it may only add to today's
  timeline, never start a second story. **Every day has its own page:** the next day is either a new
  story or the same one at the new day's URL with its timeline (`build_lead`; `Runner.carry_over`
  when the run found nothing new). The earlier day's page is rendered once more and says that the
  updates go on at the new day's page (`close_day_page`). Only an out-of-state lead isn't carried. `STALE_ALERT_HOURS` = 42.
  (Twice a day from 16 Dec, hourly before.) —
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
- **Story URL since 25 Dec 2026: `breaking/YYYYMMDD/`**, the page's IST date
  (`store.story_id_for`), like `/editor/YYYYMMDD/`. From 7 to 25 Dec
  every story that led (59, up to five a day) had a page at a 12-hex code. `scripts/migrate_story_urls.py`
  (one-off, 25 Dec 2026) kept one per day at its date URL (the noon snapshot's story, since the
  snapshot's canonical names it; random where there was none) and removed 40; all 59 code folders and
  `story/<id>/` are noindex stubs to that day's page, which every scanner skips. `config.STORY_ID_RE`
  still accepts a code (same pattern in `gen-daily.js`, `index.html`, `breaking.yml`).
  **Noon copies are gone too** (same day): until then a 12:00 job froze the live page at
  `breaking/YYYY/MM/DD/` (153 of them). `scripts/migrate_dated_urls.py` (one-off) moved the 135 days
  without a date page (21 Jul - 6 Dec, share card `og.png` included) to `breaking/YYYYMMDD/` and
  removed the 18 copies of 8-25 Dec; every old address is a noindex stub. So `/breaking` has **one
  page a day at one address format**. Pages up to 6 Dec are those snapshots (`mode="archive"` in
  `render.py`, kept only for the tests); the 13 oldest predate the pipeline (`contract.is_legacy`).
  Where the notes below say "cluster id", they describe that older form.
- **Story pages — `breaking/<story_id>/`** (7 Dec 2026; the pages
  Google can rank). **No `story/` in the URL** (owner, 7 Dec 2026): the id (`config.STORY_ID_RE`,
  `config.is_story_slug`) sits right under `/breaking/` and can't clash with `archive/` or a year
  folder. The first two pages lived at `/breaking/story/<id>/` for a day; those folders now hold
  noindex meta-refresh stubs (scanners skip them: `story` isn't an id). Every
  story that leads gets its own permanent page **the hour it first leads**; before, a story got a
  lasting URL only at the noon snapshot (which GitHub often runs hours late), and ~2 of the ~3
  stories a day never got one. Facebook/YouTube win on fresh news because every post is a
  permanent URL from minute one; this does the same.
  - **Identity:** `lead.story_id` + `lead.story_started_at` (`pipeline.build_lead`): the page's
    IST date and when that page began (`started_at` = when the story itself began). They stay while
    the story develops within the day; the next day, or when a retired story comes back
    (`store.recover_arc`), the story and its timeline go on under that day's id. A lead without a usable
    id gets the date it began (`store.ensure_story_identity`). `config.STORY_ID_RE` guards the path.
  - **Writes:** `Runner.write_story_page` on every publish (the timeline grows while it leads;
    og:image `/breaking/og.png?v=<id>`), and once more at the rollover with `replaced_at`
    ("… तक जयपुर ब्रेकिंग की मुख्य खबर रही" note, og:image = `config.DEFAULT_OG_IMAGE`, because
    `breaking/og.png` is overwritten and a 300 KB copy per story would bloat the repo). Render
    `mode="story"`: NewsArticle, `datePublished` = story start, no refresh, contract-checked;
    title `<headline> | ब्रेकिंग, 7 दिसंबर 2026` (dated from the story's start, ≤ 60; since 17 Dec 2026 — two stories on the same event, 7 and 9 Dec, clipped to one identical title and failed the SEO guard). The live page links it
    ("स्थायी लिंक"); `RENDER_VERSION` 16 (22 Dec 2026: nothing before `<html>`, see below).
  - **Discovery:** `syndicate.scan_archive` = every day's page (`breaking/YYYYMMDD/`, noindex stubs
    skipped), the one list behind `rss.xml`, `news-sitemap.xml` (today's and yesterday's pages), the
    archive index, the dropdown, the footer and संबंधित खबरें. `breaking.yml`'s IndexNow step sends
    `/breaking/`, the archive and the story page; `sitemap.xml` lists every day (`scanBreakingDays`).
  - `check_breaking_page.py --all` checks every day's page in `story` mode (legacy ones by their
    skeleton). Tests: `scripts/breaking/tests/test_story_pages.py`.
- **Listings** — `Runner.refresh_listings`, called by `run_live` after a publish: `rss.xml`,
  `news-sitemap.xml`, `breaking/archive/` + `editions.json`, and the anchored blocks on every page.
  `scripts/build_breaking_archive.py` runs the same by hand, and `breaking-archive.yml` at 12:00 IST as a
  re-check (started by the timer; no cron) that commits only if something differs, normally nothing.
  Both breaking workflows share the `breaking` concurrency group and rebase-retry their push; they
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
- **Past days' pages** (`breaking/YYYYMMDD/`) are frozen: only four anchored blocks are ever rewritten
  (by the daily run or `build_breaking_archive.py --refresh-pages`): `<!--RELATED-->`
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
