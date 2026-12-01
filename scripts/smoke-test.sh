#!/usr/bin/env bash
# End-to-end smoke test of a running DonorLink API.
# Usage: scripts/smoke-test.sh http://127.0.0.1:8000
# Creates a test centre, a donor and a donation, then checks the business rules and the metrics.
set -euo pipefail

BASE="${1:?usage: smoke-test.sh BASE_URL}"
CENTRE="SMOKE-$(date +%s)"
# Needs only bash, curl and sed, so it runs on CI runners, in Jenkins and on any workstation.
field() { sed -nE "s/.*\"$1\": ?\"?([^\",}]*)\"?.*/\1/p"; }
post() { curl -s -o /tmp/smoke-body -w '%{http_code}' -X POST "$BASE$1" -H 'content-type: application/json' -d "$2"; }
check() { if [ "$2" = "$3" ]; then echo "ok   $1 ($2)"; else echo "FAIL $1: expected $3, got $2"; cat /tmp/smoke-body; exit 1; fi; }

echo "Smoke test against $BASE"
for i in $(seq 1 30); do
  if curl -fs "$BASE/ready" >/dev/null; then break; fi
  [ "$i" = 30 ] && { echo "FAIL API not ready"; exit 1; }
  sleep 2
done
check "GET /ready" "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/ready")" 200

check "create centre" "$(post /centres "{\"code\":\"$CENTRE\",\"name\":\"Smoke test centre\",\"city\":\"Milan\"}")" 201
check "create donor" "$(post /donors '{"blood_type":"O-"}')" 201
DONOR=$(field code < /tmp/smoke-body)

check "first donation" "$(post /donations "{\"donor_code\":\"$DONOR\",\"centre_code\":\"$CENTRE\"}")" 201
check "stock after donation" "$(field units < /tmp/smoke-body)" 1
check "second donation same day refused" "$(post /donations "{\"donor_code\":\"$DONOR\",\"centre_code\":\"$CENTRE\"}")" 409
check "issue more than the stock refused" "$(post /stock/issue "{\"centre_code\":\"$CENTRE\",\"blood_type\":\"O-\",\"units\":2}")" 409
check "issue one unit" "$(post /stock/issue "{\"centre_code\":\"$CENTRE\",\"blood_type\":\"O-\",\"units\":1}")" 200

if curl -s "$BASE/metrics" | grep -q "donorlink_stock_units{blood_type=\"O-\",centre=\"$CENTRE\"} 0.0"; then
  echo "ok   stock metric exposed"
else
  echo "FAIL stock metric missing"; exit 1
fi
echo "Smoke test passed"
