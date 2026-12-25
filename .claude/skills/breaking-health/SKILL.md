---
name: breaking-health
description: Diagnose /breaking - why the same story keeps showing, whether the AI editor or the keyword heuristic picked the lead, and whether runs are happening. Use when asked "why is the same news showing", "is /breaking stuck", or to check a /breaking run.
argument-hint: "[question or date, e.g. 2026-12-19]"
allowed-tools: Read, Grep, Glob, Bash(python scripts/check_breaking_health.py *), Bash(python3 scripts/check_breaking_health.py *), Bash(git log *)
---

# /breaking health check

Question / focus: `$ARGUMENTS`

1. `python scripts/check_breaking_health.py --runs 20`: exits 1 when the page is stuck. Quote its lines.
2. Read `scripts/breaking/data/state.json`: `generated_at`, `lead.headline`, `lead.story_id`,
   `lead.story_started_at`, `checked_at`, and the last entries of `run_log` and `story_log`. Convert times to IST.
3. `git log --since="3 days ago" --format="%h %ad %s" --date=iso -- breaking/index.html scripts/breaking/data/state.json`:
   is the 11:30 IST run committing? (18:30 is a retry; it steps aside when 11:30 worked.)
4. Interpret it with `.claude/rules/breaking.md`:
   - A healthy run logs `editor: #N [beat/sev] …`. `falling back to the heuristic pick` means
     the AI editor pass failed (see "Editor pass failures").
   - "Nothing usable" is a success: it only refreshes the `अंतिम जाँच` stamp and keeps the story.
   - There is one story a day: once one has begun today, later runs only add to its timeline
     (`today already has its breaking story`). That is by design, not a stuck page.
   - A running story keeps the page while the AI judges it trending, and is overridden only after
     `LEAD_HARD_HOURS` with nothing new.
   - Run logs aren't in the repo. If they're needed, say which `breaking.yml` run to open
     (GitHub → Actions → the run → "build" step).

Answer in plain words, in bullets: what is showing, since when (IST), why, and whether anything is
actually broken. If something is broken, name the next step.
