#!/usr/bin/env bash
# Start the daily editorial (editor.yml) when today's post is still missing.
#
# GitHub drops most scheduled runs in this repo: on 2, 6 and 7 Dec 2026 the day
# had no editorial at 07:00 IST because editor.yml's slots never started (or the
# one that started failed). The /breaking and news jobs run far more often, so
# each ends with this check and starts editor.yml by workflow_dispatch (which,
# unlike other events, may be sent with the workflow's own GITHUB_TOKEN).
#
# It does nothing before 07:05 IST, when the post exists, when an editor.yml run
# started in the last 100 minutes (it may still be running, or the AI may be
# down), or after 4 runs today (a whole day of AI outage costs at most that).
# Warn-only: always exits 0, so it can never fail the job that calls it.
#
# Needs GH_TOKEN (actions: write) and GITHUB_REPOSITORY; run from the repo root.
set -u

now=$((10#$(TZ=Asia/Kolkata date +%H%M)))
if [ "$now" -lt 705 ]; then
  echo "Editorial: before 07:05 IST — nothing to check."
  exit 0
fi
today=$(TZ=Asia/Kolkata date +%Y-%m-%d)
post="scripts/editor/_editorials/${today:0:4}/${today:5:2}/$today.md"
if [ -f "$post" ]; then
  echo "Editorial: $post exists."
  exit 0
fi

api="repos/${GITHUB_REPOSITORY}/actions/workflows/editor.yml"
# Runs that could write a post (a push only re-renders), created since $1.
runs_since() {
  gh api "$api/runs?per_page=50&created=%3E%3D$1" \
    --jq '[.workflow_runs[] | select(.event != "push")] | length'
}
recent=$(runs_since "$(date -u -d '-100 minutes' +%Y-%m-%dT%H:%M:%SZ)") || {
  echo "::warning::Editorial: could not list editor.yml runs."; exit 0; }
if [ "$recent" -gt 0 ]; then
  echo "Editorial: $post is missing, but editor.yml started in the last 100 minutes — waiting."
  exit 0
fi
day=$(runs_since "$(date -u -d "$today 00:00 +0530" +%Y-%m-%dT%H:%M:%SZ)") || day=0
if [ "$day" -ge 4 ]; then
  echo "::warning::Editorial: $post is still missing after $day editor.yml runs today — not starting another."
  exit 0
fi
if gh api -X POST "$api/dispatches" -f ref=main >/dev/null; then
  echo "::notice::Editorial: $post was missing — started editor.yml."
else
  echo "::warning::Editorial: $post is missing and editor.yml could not be started."
fi
exit 0
