#!/usr/bin/env bash
# P1: the deployed app is RUNNING and serves the UI and API with a bearer token. Then the
# API smoke (compile, runs, saves) against the deployed URL.
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE="${PROFILE:-DEFAULT}"
APP="${APP:-geocanvas}"
info=$(databricks apps get "$APP" -p "$PROFILE" -o json)
url=$(echo "$info" | python3 -c 'import sys,json; print(json.load(sys.stdin)["url"])')
state=$(echo "$info" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["compute_status"]["state"], d.get("app_status",{}).get("state"))')
echo "app $APP: $state at $url"
[[ "$state" == "ACTIVE RUNNING" ]] || { echo "FAIL: app is not running"; exit 1; }
token=$(databricks auth token -p "$PROFILE" | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')
code=$(curl -s -o /tmp/gc-index.html -w '%{http_code}' -H "Authorization: Bearer $token" "$url/")
grep -q '<div id="root">' /tmp/gc-index.html && echo "PASS  / serves the UI ($code)" || { echo "FAIL  / returned $code"; exit 1; }
kinds=$(curl -s -H "Authorization: Bearer $token" "$url/api/catalog" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)["transformers"]))')
echo "PASS  /api/catalog lists $kinds transformers"
.venv/bin/python scripts/smoke_api.py "$url" --token-profile "$PROFILE"
