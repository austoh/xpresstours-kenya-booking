#!/usr/bin/env bash
# Does the CDN actually sit in front of the site, and is it caching?
#
# Usage:  ./deploy/cdn-check.sh https://xpresstours.com
#
# Checks the public address only — nothing local. Exits 1 if anything is wrong,
# so it can be run from cron after a deploy.
set -u

BASE="${1:-}"
if [ -z "$BASE" ]; then
  echo "Usage: $0 https://your-domain" >&2
  exit 2
fi
BASE="${BASE%/}"

FAILED=0
ok()   { printf '  ok    %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; FAILED=1; }

# headers_of URL [curl args…] — response headers, CRs stripped, body discarded.
headers_of() {
  local url="$1"; shift
  curl -sS -D - -o /dev/null --max-time 20 "$@" "$url" 2>/dev/null | tr -d '\r'
}
header() {  # header NAME < headers
  awk -v want="$(printf '%s' "$1" | tr 'A-Z' 'a-z')" \
      'tolower(substr($0,1,length(want)+1))==want":" {sub(/^[^:]*:[[:space:]]*/,""); print; exit}'
}
status_of() { printf '%s' "$1" | awk 'NR==1{print $2}'; }

echo "Checking $BASE"

# 1. It answers at all, over HTTPS.
HOME_HDR="$(headers_of "$BASE/" --compressed)"
CODE="$(status_of "$HOME_HDR")"
if [ "$CODE" = "200" ]; then ok "site answers 200"; else bad "site answered ${CODE:-nothing}"; fi

# 2. Cloudflare is the one answering, not the origin directly.
if printf '%s' "$HOME_HDR" | grep -qi '^cf-ray:'; then
  ok "served through Cloudflare ($(header 'cf-ray' <<<"$HOME_HDR"))"
elif [ "$(header 'server' <<<"$HOME_HDR" | tr 'A-Z' 'a-z')" = "cloudflare" ]; then
  ok "served through Cloudflare (server: cloudflare)"
else
  bad "no Cloudflare headers — the domain is probably still pointing straight at the origin"
fi

# 3. Pages must not be cached at the edge.
HTML_CF="$(header 'cf-cache-status' <<<"$HOME_HDR" | tr 'A-Z' 'a-z')"
case "$HTML_CF" in
  hit|stale|updating) bad "HTML page served from the edge cache ($HTML_CF) — dynamic pages must not be cached" ;;
  *) ok "home page not edge-cached (${HTML_CF:-no cf-cache-status})" ;;
esac
if header 'cache-control' <<<"$HOME_HDR" | grep -qi 'no-cache'; then
  ok "home page tells caches to revalidate"
else
  bad "home page is missing its no-cache header"
fi

# 4. Compression on the page itself.
if header 'content-encoding' <<<"$HOME_HDR" | grep -Eqi 'gzip|br'; then
  ok "home page compressed ($(header 'content-encoding' <<<"$HOME_HDR"))"
else
  bad "home page arrives uncompressed"
fi

# 5. Static files: versioned URL, long lifetime, edge HIT on the second ask.
HTML="$(curl -sS --compressed --max-time 20 "$BASE/" 2>/dev/null || true)"
check_asset() {
  local label="$1" path="$2" hdr1 hdr2 cf cc enc
  if [ -z "$path" ]; then bad "no $label URL found in the home page"; return; fi
  # --compressed is what a browser asks for; that is the copy being measured.
  hdr1="$(headers_of "$BASE$path" --compressed)"
  hdr2="$(headers_of "$BASE$path" --compressed)"
  case "$path" in
    *"?v="*) ok "$label URL is versioned" ;;
    *) bad "$label URL has no ?v= stamp — a one-year cache would go stale" ;;
  esac
  cc="$(header 'cache-control' <<<"$hdr2")"
  if printf '%s' "$cc" | grep -q 'max-age=31536000'; then
    ok "$label cached for a year ($cc)"
  else
    bad "$label cache lifetime is '${cc:-none}'"
  fi
  cf="$(header 'cf-cache-status' <<<"$hdr2" | tr 'A-Z' 'a-z')"
  case "$cf" in
    hit|revalidated) ok "$label served from the edge ($cf)" ;;
    *) bad "$label not cached at the edge (${cf:-no cf-cache-status})" ;;
  esac
  enc="$(header 'content-encoding' <<<"$hdr2")"
  case "$path" in
    *.svg|*.css|*.js)
      if printf '%s' "$enc" | grep -Eqi 'gzip|br'; then ok "$label compressed ($enc)"; else bad "$label not compressed"; fi
      ;;
  esac
}

check_asset "stylesheet" "$(printf '%s' "$HTML" | grep -o '/static/css/style\.css?v=[0-9]*' | head -1)"
check_asset "photo" "$(printf '%s' "$HTML" | grep -o '/static/img/sm/[A-Za-z0-9_-]*\.jpg?v=[0-9]*' | head -1)"

echo
if [ "$FAILED" = 0 ]; then
  echo "CDN looks right: pages fresh, files cached at the edge."
else
  echo "Something is off — see the FAIL lines above (deploy/cdn.md has the fixes)."
fi
exit "$FAILED"
