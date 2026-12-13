#!/usr/bin/env python3
"""Copy the stay photos that live on other websites onto our own server.

The stays page used to load each hotel's picture straight from that hotel's
website: 83 different servers, some sending 4K files. That made the page take
many seconds on a phone, and a hotel that blocks hotlinking showed no picture.

This script downloads each picture once, shrinks it to 1200 px wide, saves it
under static/uploads/stays/, and points the row at the local copy.

    ./venv/bin/python localise_stay_photos.py            # do it
    ./venv/bin/python localise_stay_photos.py --dry-run  # what it would do

Safe to run again: rows that already point at /static/ are skipped.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

import psycopg
from PIL import Image

MAX_WIDTH = 1200
QUALITY = 78
TIMEOUT = 25
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
OUT_DIR = os.path.join("static", "uploads", "stays")
TABLES = ("supplier", "hotel_stay")


def slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return (s or fallback)[:60]


def fetch(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "image/avif,image/webp,image/jpeg,image/png,*/*;q=0.8",
            "Accept-Language": "en-GB,en;q=0.9",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
        return resp.read(12 * 1024 * 1024)


def shrink(data: bytes) -> bytes:
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    if img.width > MAX_WIDTH:
        h = round(img.height * MAX_WIDTH / img.width)
        img = img.resize((MAX_WIDTH, h), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return out.getvalue()


def main() -> int:
    dry = "--dry-run" in sys.argv
    dsn = os.environ.get("DATABASE_URL", "")
    if not dsn:
        print("DATABASE_URL is not set")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)

    saved = kept = failed = 0
    before = after = 0
    with psycopg.connect(dsn) as conn:
        for table in TABLES:
            try:
                rows = conn.execute(
                    f"select id, name, photo_url from {table} "
                    "where photo_url like 'http%' order by id"
                ).fetchall()
            except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
                continue
            for row_id, name, url in rows:
                digest = hashlib.sha1(url.encode()).hexdigest()[:8]
                filename = f"{slug(name, table)}-{row_id}-{digest}.jpg"
                target = os.path.join(OUT_DIR, filename)
                rel = f"/static/uploads/stays/{filename}"
                try:
                    if not os.path.exists(target):
                        if dry:
                            print(f"would fetch {url}")
                            kept += 1
                            continue
                        data = fetch(url)
                        before += len(data)
                        data = shrink(data)
                        after += len(data)
                        with open(target, "wb") as fh:
                            fh.write(data)
                    size = os.path.getsize(target)
                    if dry:
                        print(f"have {rel} ({size // 1024} KB)")
                    else:
                        conn.execute(
                            f"update {table} set photo_url=%s where id=%s", (rel, row_id)
                        )
                    kept += 1
                except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
                    failed += 1
                    print(f"skip {table} {row_id} {name}: {exc}")
                saved += 1
                if saved % 10 == 0 and not dry:
                    conn.commit()
                    print(f"  {saved} done…")
        if not dry:
            conn.commit()

    print(
        f"\n{saved} rows, {kept} local, {failed} left as they were"
        + ("" if dry else f", downloaded {before // 1024} KB → saved {after // 1024} KB")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
