#!/bin/bash
# Put a local nginx in front of the site, the way the live server has it.
#
#   ./deploy/nginx-local.sh start     # nginx on http://127.0.0.1:3000
#   ./deploy/nginx-local.sh stop
#   ./deploy/nginx-local.sh status
#
# This machine has no nginx of its own and no root, so the first start builds a
# small copy into var/nginx. It leaves out the rewrite, gzip and SSL parts, which
# need libraries that are not here; the proxy is the part we want to test.
#
# nginx takes the public port and the site moves behind it:
#   PORT=3001 BIND=127.0.0.1 ./deploy/restart.sh
set -uo pipefail
cd "$(dirname "$0")/.."

PREFIX="$PWD/var/nginx"
BIN="$PREFIX/sbin/nginx"
VER=1.26.2
PORT=3000

build() {
    echo "building a local nginx in var/nginx (about a minute)"
    mkdir -p var
    [ -f var/nginx.tar.gz ] ||
        curl -fsSL -o var/nginx.tar.gz "https://nginx.org/download/nginx-$VER.tar.gz" ||
        { echo "could not download nginx; is there internet?" >&2; return 1; }
    rm -rf var/nginx-src
    mkdir var/nginx-src
    tar xzf var/nginx.tar.gz -C var/nginx-src --strip-components=1 || return 1
    ( cd var/nginx-src &&
      ./configure --prefix="$PREFIX" \
          --without-http_rewrite_module --without-http_gzip_module \
          --without-http_access_module --without-http_auth_basic_module \
          --without-http_autoindex_module >/dev/null &&
      make -j4 >/dev/null && make install >/dev/null ) ||
        { echo "the nginx build failed; see var/nginx-src/objs" >&2; return 1; }
    rm -rf var/nginx-src var/nginx.tar.gz
}

running() {
    [ -f "$PREFIX/logs/nginx.pid" ] && kill -0 "$(cat "$PREFIX/logs/nginx.pid")" 2>/dev/null
}

[ -x "$BIN" ] || build || exit 1

# make install writes nginx's own starter config, which serves files instead of
# passing them to the site, so ours is copied in before every start.
cp "deploy/nginx/nginx-local.conf" "$PREFIX/conf/nginx.conf"

case "${1:-start}" in
    start)
        if running; then echo "nginx is already up on port $PORT"; exit 0; fi
        "$BIN" -t 2>&1 | grep -v 'successful' || true
        "$BIN" || { echo "nginx did not start; see var/nginx/logs/error.log" >&2; exit 1; }
        echo "nginx is up: http://127.0.0.1:$PORT"
        ;;
    stop)
        if running; then "$BIN" -s stop && echo "nginx stopped"; else echo "nginx is not running"; fi
        ;;
    status)
        if running; then echo "nginx is up: http://127.0.0.1:$PORT"; else echo "nginx is not running"; fi
        ;;
    *)
        echo "use: $0 start|stop|status" >&2; exit 2 ;;
esac
