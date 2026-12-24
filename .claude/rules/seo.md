---
paths:
  - "scripts/check_seo.py"
  - "scripts/indexnow.js"
  - ".github/workflows/seo-checks.yml"
  - ".github/workflows/daily-snapshot.yml"
  - "robots.txt"
  - "*sitemap*.xml"
---

# SEO guard

> Loaded automatically when Claude works on the files listed above (path-scoped rule). Moved verbatim from the root `CLAUDE.md`, whose section map points here.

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
