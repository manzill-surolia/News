---
name: rebuild-site
description: Apply a News template, footer, header-nav or sitemap change to every generated page by running gen-daily.js's rebuildSitePages one-off (never re-snapshots today's news), then prove it is idempotent. Use after editing scripts/gen-daily.js builders, siteLinksBlock, FEED_LINKS, SITEMAP_FILES or buildSitemapPage.
allowed-tools: Read, Bash(node *), Bash(git status *), Bash(git diff *), Bash(python scripts/check_seo.py *), Bash(python3 scripts/check_seo.py *)
---

# Rebuild the News site pages

`rebuildSitePages` rewrites listing pages, `sitemap/`, both XML sitemaps, `editions.xml`,
`archive/editions.json`, the generated strips of every frozen daily page (`patchDailyPage`) and
the homepage footer. **It never writes a day's news content.** Don't run the full
`node scripts/gen-daily.js` instead: after noon it would re-snapshot today with the current feed.

1. `node --check scripts/gen-daily.js`
2. Run: `node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"`
3. `git diff --stat`: summarise which kinds of files changed (listing pages, daily pages, sitemaps, `index.html`).
4. Run step 2 again. `git diff --stat` must not change: report any file that did (that's a bug in the generator).
5. `python scripts/check_seo.py`: must pass.

Report: the counts per file kind, idempotency PASS/FAIL, and SEO PASS/FAIL. Don't commit; the
caller does that, all generated files in one commit (every push costs a Pages build).
