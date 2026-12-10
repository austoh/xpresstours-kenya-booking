"""Find one good photo per hotel from the hotel's own website.

Run from the app folder:  .venv/bin/python /tmp/find_photos.py
Writes /tmp/photos2.json: [{name, site, image, width, height}] or {name, site, error}.
"""

import json
import re
import ssl
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, ".")
import site_db  # noqa: E402

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,*/*",
    "Accept-Language": "en-GB,en;q=0.9",
}

BAD = re.compile(
    r"logo|icon|sprite|placeholder|favicon|avatar|og-default|social-share|"
    r"contact-us|brand-identity|gym|badge|payment|award|flag|map|screenshot",
    re.I,
)


def size_of(data: bytes):
    """(width, height) of a JPEG, PNG, GIF or WebP, or None."""
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return w, h
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2 : i + 4])[0]
            i += 2 + length
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    if data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return w, h
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X":
            w = int.from_bytes(data[24:27], "little") + 1
            h = int.from_bytes(data[27:30], "little") + 1
            return w, h
        if chunk == b"VP8 ":
            w = int.from_bytes(data[26:28], "little") & 0x3FFF
            h = int.from_bytes(data[28:30], "little") & 0x3FFF
            return w, h
    return None


def fetch(url, limit=600000):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(limit), r.geturl(), r.headers.get("Content-Type", "")
    except urllib.error.URLError as exc:
        # A property whose certificate has lapsed still has a public page. Read
        # it, and let the picture be checked like any other.
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            raise
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.read(limit), r.geturl(), r.headers.get("Content-Type", "")


def candidates(html, base):
    found = []
    for pattern in (
        r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
        r'"image"\s*:\s*"([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
        r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
        # Most hotel sites now load the big picture only when it scrolls into
        # view, so the address sits in a lazy attribute or a srcset.
        r'<img[^>]+data-(?:src|lazy-src|original|bg)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
        r'<img[^>]+srcset=["\']([^"\',\s]+\.(?:jpg|jpeg|png|webp)[^"\']*)',
        r'<source[^>]+srcset=["\']([^"\',\s]+\.(?:jpg|jpeg|png|webp)[^"\']*)',
        r'url\(["\']?([^"\')]+\.(?:jpg|jpeg|png|webp)[^"\')]*)',
    ):
        for match in re.findall(pattern, html, re.I):
            url = urllib.parse.urljoin(base, match.replace("&amp;", "&"))
            if url not in found:
                found.append(url)
    return found


def good(url):
    """Download a candidate and say whether it is a usable photo."""
    if BAD.search(url):
        return None
    try:
        data, _, kind = fetch(url, 400000)
    except Exception:
        return None
    if "image" not in kind.lower() and not data[:4] in (b"\xff\xd8\xff\xe0", b"\x89PNG"):
        return None
    dims = size_of(data)
    if not dims:
        return None
    w, h = dims
    if w < 700 or h < 380:
        return None
    if w / h < 1.1:          # portrait or square: a card wants a wide picture
        return None
    return w, h


def one(row):
    name, site = row["name"], row["website"]
    try:
        html, final, _ = fetch(site)
        html = html.decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001
        return {"name": name, "site": site, "error": f"page: {str(exc)[:50]}"}
    for url in candidates(html, final)[:14]:
        dims = good(url)
        if dims:
            return {"name": name, "site": site, "image": url, "width": dims[0], "height": dims[1]}
    return {"name": name, "site": site, "error": "no usable photo"}


def main():
    db = site_db.connect()
    rows = db.execute(
        "SELECT name, website FROM supplier WHERE website <> '' "
        "AND area NOT IN ('flights','bed-and-breakfast') ORDER BY name"
    ).fetchall()
    with ThreadPoolExecutor(max_workers=10) as pool:
        out = list(pool.map(one, rows))
    json.dump(out, open("/tmp/photos2.json", "w"), indent=1)
    ok = [o for o in out if o.get("image")]
    print(f"hotels: {len(out)} | with a photo: {len(ok)} | without: {len(out) - len(ok)}")
    for o in out:
        if o.get("image"):
            print(f"  OK   {o['name'][:38]:<38} {o['width']}x{o['height']} {o['image'][:70]}")
    for o in out:
        if not o.get("image"):
            print(f"  MISS {o['name'][:38]:<38} {o['error']}")


if __name__ == "__main__":
    main()
