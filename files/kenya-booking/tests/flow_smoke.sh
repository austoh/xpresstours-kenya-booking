#!/usr/bin/env bash
# End-to-end HTTP flow smoke test for the XpressTours site.
# Usage: BASE=http://127.0.0.1:3000 ./tests/flow_smoke.sh
# Dates must sit inside the engine's rate calendar (seeded 2026-01-01..2026-12-31)
# or the site falls back to flat "from" prices and promo codes are not checked.
set -u
BASE="${BASE:-http://127.0.0.1:3000}"
RES_DATE="${RES_DATE:-2026-12-10}"
INTL_DATE="${INTL_DATE:-2026-12-14}"
TMP="$(mktemp -d)"
PASS=0; FAIL=0; NOTES=()

ok()   { PASS=$((PASS+1)); printf '  PASS  %s\n' "$1"; }
bad()  { FAIL=$((FAIL+1)); printf '  FAIL  %s\n' "$1"; }
note() { NOTES+=("$1"); printf '  ..    %s\n' "$1"; }

get() { local out="$1" url="$2"; shift 2; curl -sS -o "$out" -w '%{http_code}' "$@" "$url"; }

echo "== XpressTours flow test against $BASE =="
STAMP="$(date +%s)"
EMAIL="flowtest+${STAMP}@example.com"

echo "-- public pages"
for path in / /packages/maasai-mara /tickets /privacy /refund /terms; do
  code=$(get "$TMP/page.html" "$BASE$path")
  if [ "$code" = "200" ]; then ok "GET $path -> 200"; else bad "GET $path -> $code"; fi
done
grep -q "XpressTours" "$TMP/page.html" && ok "branding present" || bad "branding missing"
code=$(get "$TMP/404.html" "$BASE/no-such-page")
if [ "$code" = "404" ]; then ok "unknown page -> 404"; else bad "unknown page -> $code"; fi

echo "-- booking form"
code=$(get "$TMP/book.html" "$BASE/book?package=maasai-mara&adults=2&residency=resident")
if [ "$code" = "200" ]; then ok "GET /book -> 200"; else bad "GET /book -> $code"; fi
grep -qi "Maasai Mara" "$TMP/book.html" && ok "form shows selected package" || bad "form missing package"

echo "-- validation rejects bad input"
code=$(get "$TMP/invalid.html" "$BASE/book" -X POST \
  --data-urlencode "service=package" --data-urlencode "package_slug=maasai-mara" \
  --data-urlencode "full_name=A" --data-urlencode "email=not-an-email" \
  --data-urlencode "phone=12" --data-urlencode "pickup_point=Bogus place" \
  --data-urlencode "room_type=No preference" --data-urlencode "travel_date=$RES_DATE" \
  --data-urlencode "adults=2" --data-urlencode "children=0" --data-urlencode "residency=resident")
if [ "$code" = "400" ]; then ok "invalid booking -> 400"; else bad "invalid booking -> $code"; fi
grep -q "full name" "$TMP/invalid.html" && ok "name error shown" || bad "name error missing"
grep -q "email" "$TMP/invalid.html" && ok "email error shown" || bad "email error missing"
grep -q "collect you" "$TMP/invalid.html" && ok "pickup error shown" || bad "pickup error missing"

echo "-- resident booking (KES, engine-priced)"
code=$(get "$TMP/created.html" "$BASE/book" -X POST -D "$TMP/h1.txt" \
  --data-urlencode "service=package" --data-urlencode "package_slug=maasai-mara" \
  --data-urlencode "full_name=Flow Test Resident" --data-urlencode "email=$EMAIL" \
  --data-urlencode "phone=+254712345678" --data-urlencode "country=Kenya" \
  --data-urlencode "pickup_point=Nairobi hotel or residence" --data-urlencode "room_type=No preference" \
  --data-urlencode "travel_date=$RES_DATE" --data-urlencode "adults=2" --data-urlencode "children=0" \
  --data-urlencode "residency=resident" --data-urlencode "notes=automated flow test")
if [ "$code" = "303" ]; then ok "resident booking -> 303 redirect"; else bad "resident booking -> $code"; fi
REF=$(grep -i '^location:' "$TMP/h1.txt" | tr -d '\r' | sed 's/.*\///')
note "resident reference: ${REF:-<none>}"

if [ -n "${REF:-}" ]; then
  echo "-- confirmation page"
  code=$(get "$TMP/conf.html" "$BASE/booking/$REF")
  if [ "$code" = "200" ]; then ok "GET /booking/$REF -> 200"; else bad "GET /booking/$REF -> $code"; fi
  grep -q "$REF" "$TMP/conf.html" && ok "reference on confirmation" || bad "reference missing"
  grep -q "86,520" "$TMP/conf.html" && ok "engine total KES 86,520 shown" || bad "expected total 86,520 not on confirmation"
  grep -q "25,960" "$TMP/conf.html" && ok "30% deposit KES 25,960 shown" || bad "expected deposit 25,960 not shown"
  grep -q "KES" "$TMP/conf.html" && ok "KES currency shown" || bad "KES missing"

  echo "-- payment page"
  code=$(get "$TMP/pay.html" "$BASE/pay/$REF")
  if [ "$code" = "200" ]; then ok "GET /pay/$REF -> 200"; else bad "GET /pay/$REF -> $code"; fi
  grep -qi "mpesa" "$TMP/pay.html" && ok "M-Pesa form on pay page" || bad "M-Pesa form missing"

  echo "-- M-Pesa demo submit"
  code=$(get "$TMP/mpesa.html" "$BASE/pay/$REF/mpesa" -X POST -D "$TMP/h2.txt" --data-urlencode "phone=0712345678")
  loc=$(grep -i '^location:' "$TMP/h2.txt" | tr -d '\r' | sed 's/[Ll]ocation: //')
  note "mpesa submit -> $code ${loc:+(to $loc)}"
  if [ "$code" = "303" ] || [ "$code" = "200" ]; then ok "M-Pesa submit handled (no crash)"; else bad "M-Pesa submit -> $code"; fi
  if [ -n "${loc:-}" ]; then
    code=$(get "$TMP/pay2.html" "$BASE$loc")
    grep -qi "demo\|not configured\|not set up\|M-Pesa" "$TMP/pay2.html" && ok "pay page explains M-Pesa state" || note "no demo notice text found"
  fi
fi

echo "-- international booking (USD)"
EMAIL2="flowtest+intl${STAMP}@example.com"
code=$(get "$TMP/created2.html" "$BASE/book" -X POST -D "$TMP/h3.txt" \
  --data-urlencode "service=package" --data-urlencode "package_slug=maasai-mara" \
  --data-urlencode "full_name=Flow Test International" --data-urlencode "email=$EMAIL2" \
  --data-urlencode "phone=+447700900123" --data-urlencode "country=United Kingdom" \
  --data-urlencode "pickup_point=Nairobi hotel or residence" --data-urlencode "room_type=No preference" \
  --data-urlencode "travel_date=$INTL_DATE" --data-urlencode "adults=2" --data-urlencode "children=0" \
  --data-urlencode "residency=international" --data-urlencode "notes=automated flow test")
if [ "$code" = "303" ]; then ok "international booking -> 303"; else bad "international booking -> $code"; fi
REF2=$(grep -i '^location:' "$TMP/h3.txt" | tr -d '\r' | sed 's/.*\///')
note "international reference: ${REF2:-<none>}"
if [ -n "${REF2:-}" ]; then
  code=$(get "$TMP/conf2.html" "$BASE/booking/$REF2")
  grep -q "USD" "$TMP/conf2.html" && ok "USD total shown to international visitor" || bad "USD total missing"
  grep -q "1,926" "$TMP/conf2.html" && ok "engine total USD 1,926 shown" || bad "expected USD 1,926 not shown"
  grep -q "578" "$TMP/conf2.html" && ok "30% deposit USD 578 shown" || bad "expected USD deposit 578 not shown"
  grep -q "KES" "$TMP/conf2.html" && ok "KES settlement amount shown too" || note "no KES line on USD booking"
fi

echo "-- real promo code (MARA5K) discounts the trip"
EMAIL4="flowtest+realpromo${STAMP}@example.com"
code=$(get "$TMP/realpromo.html" "$BASE/book" -X POST -D "$TMP/h4.txt" \
  --data-urlencode "service=package" --data-urlencode "package_slug=maasai-mara" \
  --data-urlencode "full_name=Flow Test Real Promo" --data-urlencode "email=$EMAIL4" \
  --data-urlencode "phone=+254712345680" --data-urlencode "country=Kenya" \
  --data-urlencode "pickup_point=Nairobi hotel or residence" --data-urlencode "room_type=No preference" \
  --data-urlencode "travel_date=$RES_DATE" --data-urlencode "adults=2" --data-urlencode "children=0" \
  --data-urlencode "residency=resident" --data-urlencode "promo_code=MARA5K")
if [ "$code" = "303" ]; then ok "promo booking accepted -> 303"; else bad "promo booking -> $code"; fi
REF4=$(grep -i '^location:' "$TMP/h4.txt" | tr -d '\r' | sed 's/.*\///')
if [ -n "${REF4:-}" ]; then
  code=$(get "$TMP/conf4.html" "$BASE/booking/$REF4")
  grep -q "81,520" "$TMP/conf4.html" && ok "discounted total KES 81,520 shown" || bad "discounted total 81,520 not shown"
  grep -q "24,460" "$TMP/conf4.html" && ok "discounted deposit KES 24,460 shown" || bad "discounted deposit 24,460 not shown"
  grep -qi "MARA5K" "$TMP/conf4.html" && ok "promo code shown on confirmation" || note "promo code not named on confirmation"
fi

echo "-- fake promo code is refused, not silently dropped"
EMAIL3="flowtest+promo${STAMP}@example.com"
code=$(get "$TMP/promo.html" "$BASE/book" -X POST \
  --data-urlencode "service=package" --data-urlencode "package_slug=maasai-mara" \
  --data-urlencode "full_name=Flow Test Promo" --data-urlencode "email=$EMAIL3" \
  --data-urlencode "phone=+254712345679" --data-urlencode "country=Kenya" \
  --data-urlencode "pickup_point=Nairobi hotel or residence" --data-urlencode "room_type=No preference" \
  --data-urlencode "travel_date=$RES_DATE" --data-urlencode "adults=2" --data-urlencode "children=0" \
  --data-urlencode "residency=resident" --data-urlencode "promo_code=TOTALLYFAKE")
if [ "$code" = "409" ]; then ok "fake promo -> 409"; else bad "fake promo -> $code"; fi
grep -qi "does not exist\|could not be applied" "$TMP/promo.html" && ok "promo error explained to customer" || bad "promo error not explained"

echo "-- admin"
( PORT=3001 ADMIN_KEY=smoke-key setsid nohup .venv/bin/python app.py >/tmp/flow_admin.log 2>&1 & echo $! >/tmp/flow_admin.pid )
sleep 5
jar="$TMP/cookies.txt"
code=$(curl -sS -o "$TMP/login.html" -w '%{http_code}' -c "$jar" -X POST --data-urlencode "key=smoke-key" "http://127.0.0.1:3001/admin/login")
if [ "$code" = "303" ] || [ "$code" = "302" ]; then ok "admin login accepted"; else bad "admin login -> $code"; fi
code=$(curl -sS -o "$TMP/admin.html" -w '%{http_code}' -b "$jar" "http://127.0.0.1:3001/admin?q=$REF")
if [ "$code" = "200" ]; then ok "GET /admin -> 200"; else bad "GET /admin -> $code"; fi
grep -q "$REF" "$TMP/admin.html" && ok "booking visible in admin" || bad "booking not found in admin"
grep -qi "unpaid\|pending" "$TMP/admin.html" && ok "admin shows unpaid status" || note "no unpaid/pending label seen"
code=$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:3001/admin")
if [ "$code" = "303" ] || [ "$code" = "302" ]; then ok "admin protected without session"; else bad "admin open without session -> $code"; fi
kill "$(cat /tmp/flow_admin.pid)" 2>/dev/null

echo
echo "== result: $PASS passed, $FAIL failed =="
for n in "${NOTES[@]}"; do printf 'note: %s\n' "$n"; done
rm -rf "$TMP"
[ "$FAIL" -eq 0 ]
