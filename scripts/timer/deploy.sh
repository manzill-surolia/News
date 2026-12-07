#!/usr/bin/env bash
# Deploy scripts/timer as the Cloudflare Worker "news-timer" (cron */10 * * * *).
#
#   CLOUDFLARE_API_TOKEN=... bash scripts/timer/deploy.sh
#
# Needs a Cloudflare API token that may edit Workers (in a Claude Code session the
# proxy supplies it, so any placeholder will do). Keeps the Worker's secrets: the
# GH_TOKEN the owner adds in the dashboard survives every redeploy. Idempotent.
set -euo pipefail

cd "$(dirname "$0")"
api=https://api.cloudflare.com/client/v4
auth=(-H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN:-placeholder}")
name=news-timer

acc=${CLOUDFLARE_ACCOUNT_ID:-$(curl -fsS "${auth[@]}" "$api/accounts" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["result"][0]["id"])')}

meta=$(mktemp)
trap 'rm -f "$meta"' EXIT
cat > "$meta" <<'JSON'
{"main_module": "worker.mjs", "compatibility_date": "2026-12-01",
 "keep_bindings": ["secret_text"], "observability": {"enabled": true}}
JSON

curl -fsS -X PUT "${auth[@]}" "$api/accounts/$acc/workers/scripts/$name" \
  -F "metadata=@$meta;type=application/json" \
  -F "worker.mjs=@worker.mjs;type=application/javascript+module" \
  -F "plan.mjs=@plan.mjs;type=application/javascript+module" > /dev/null
curl -fsS -X PUT "${auth[@]}" -H 'Content-Type: application/json' \
  "$api/accounts/$acc/workers/scripts/$name/schedules" -d '[{"cron": "*/10 * * * *"}]' > /dev/null
# Only its schedule runs it: no public workers.dev URL.
curl -fsS -X POST "${auth[@]}" -H 'Content-Type: application/json' \
  "$api/accounts/$acc/workers/scripts/$name/subdomain" -d '{"enabled": false}' > /dev/null

echo "Deployed $name (cron */10 * * * *)."
curl -fsS "${auth[@]}" "$api/accounts/$acc/workers/scripts/$name/secrets" |
  python3 -c 'import json, sys
names = [s["name"] for s in json.load(sys.stdin).get("result", [])]
print("GH_TOKEN is set." if "GH_TOKEN" in names else
      "GH_TOKEN is NOT set yet: Cloudflare dashboard -> Workers & Pages -> news-timer -> Settings -> Variables and Secrets.")'
