#!/usr/bin/env bash
# End to end on a fresh, running stack: web pages load, a business signs up through the API, and the web app reads it back.
set -euo pipefail
API=${API:-http://127.0.0.1:8000}
WEB=${WEB:-http://127.0.0.1:3000}

wait_for() { curl -fsS --retry 60 --retry-delay 2 --retry-all-errors -o /dev/null "$1"; }
wait_for "$API/health"
wait_for "$WEB/login"
curl -fsS -o /dev/null "$WEB/signup"

token=$(curl -fsS "$API/api/signup" -H 'content-type: application/json' \
  -d '{"business":"Smoke Test Traders","gstin":"27AAPFU0939F1ZV","email":"smoke@example.test","password":"smoke-test-only-1234"}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')

# The web server renders this by calling the backend, so it proves the two are wired together.
curl -fsSL -b "session=$token" "$WEB/" | grep -q "Smoke Test Traders"
echo "smoke test passed"
