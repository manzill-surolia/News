---
name: verify
description: Run the News repo's pre-merge checklist (syntax, SEO guard, rebuildSitePages idempotency, /breaking and /editor tests, page contract, timer tests) and report pass/fail per step. Use before opening or merging a PR, or when asked to verify or check a change.
argument-hint: "[all|news|breaking|editor|timer]"
context: fork
agent: general-purpose
allowed-tools: Read, Grep, Glob, Bash(git status *), Bash(git diff *), Bash(node *), Bash(python *), Bash(python3 *), Bash(cd *)
---

# Verify the News repo

Scope: `$ARGUMENTS` (empty = `all`). Work from the repo root. **Do not commit, push or revert
anything**, and never run the full `node scripts/gen-daily.js` (after noon it would re-snapshot
today with the current feed). Record `git status --porcelain` first, so you can tell which
changes the checks made from the work already in progress.

## Steps (run what the scope covers; `all` = every step)

1. **Syntax** (always): `node --check` on every changed `.js`/`.mjs`
   (`git diff --name-only HEAD` plus untracked files), and a Python `ast.parse` on every changed `.py`.
2. **news**: the rebuildSitePages one-off, **twice**. The second run must change nothing
   (compare `git status --porcelain` / `git diff --stat` after each run):
   `node -e "const g=require('./scripts/gen-daily.js'); g.rebuildSitePages(g.scanEditions(), g.editionForDate(new Date()))"`
3. **breaking**:
   - `cd scripts && python -m unittest discover -s breaking/tests -t .`
   - `python scripts/check_breaking_page.py --all`
   - `python scripts/build_breaking_archive.py --refresh-pages` **twice**; the second run must be a no-op.
4. **editor**:
   - `cd scripts && python -m unittest discover -s editor/tests -t .` (AI-chain tests may skip
     without `pip install -r scripts/editor/requirements.txt`; say so and don't count it as a failure).
   - `python scripts/build_editor.py --render-only` twice (no-op on re-run).
5. **timer**: `node --test scripts/timer/plan.test.mjs`
6. **SEO guard** (always, last): `python scripts/check_seo.py`

## Report

A table, one row per step: step · command · PASS / FAIL / SKIPPED (why). For each FAIL, give
the first relevant error lines and the file:line to look at. Then list the files the checks
changed, so the caller can decide whether to commit them (the rebuild steps legitimately
refresh generated strips). Keep it short; no advice beyond what failed.
