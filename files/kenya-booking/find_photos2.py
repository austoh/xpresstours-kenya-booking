"""Second pass: a picture for the hotels the first pass could not read.

Many of these sites block a plain visit to the home page, or load the big
picture with a script. This tries the pages a hotel keeps its rooms and photos
on, the plain-http and www forms of the address, and a wider set of places the
picture address can hide in. Every picture is downloaded and measured before it
is accepted.

Run from the app folder:  .venv/bin/python find_photos2.py
"""

import json
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, ".")
import find_photos as fp  # noqa: E402
import site_db  # noqa: E402

PATHS = (
    "",
    "/rooms",
    "/accommodation",
    "/gallery",
    "/stay",
    "/suites",
    "/rooms-and-suites",
    "/our-rooms",
    "/en/rooms",
    "/photos",
)

WIDE = (
    r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
    r'"image"\s*:\s*"([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
    r'"src"\s*:\s*"([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
    r'"url"\s*:\s*"([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"',
    r'data-(?:src|lazy-src|original|bg|image|background)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)',
    r'<img[^>]+src=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)',
    r'<img[^>]+srcset=["\']([^"\',\s]+\.(?:jpg|jpeg|png|webp)[^"\']*)',
    r'<source[^>]+srcset=["\']([^"\',\s]+\.(?:jpg|jpeg|png|webp)[^"\']*)',
    r'url\(["\']?([^"\')]+\.(?:jpg|jpeg|png|webp)[^"\')]*)',
)


def forms(site):
    """The addresses worth trying for one hotel, best first."""
    out = [site]
    parts = urllib.parse.urlsplit(site)
    host = parts.netloc
    if host.startswith("www."):
        out.append(urllib.parse.urlunsplit((parts.scheme, host[4:], parts.path, "", "")))
    else:
        out.append(urllib.parse.urlunsplit((parts.scheme, "www." + host, parts.path, "", "")))
    if parts.scheme == "https":
        out.append(urllib.parse.urlunsplit(("http", host, parts.path, "", "")))
    base = [u.rstrip("/") for u in out[:3]]
    pages = []
    for root in base:
        for path in PATHS:
            pages.append(root + path)
    return pages


def pictures(html, base):
    found = []
    for pattern in WIDE:
        for match in re.findall(pattern, html, re.I):
            url = urllib.parse.urljoin(base, match.replace("&amp;", "&"))
            if url not in found:
                found.append(url)
    return found


def one(row):
    name, site = row["name"], row["website"]
    tried = 0
    for page in forms(site):
        if tried >= 4:
            break
        try:
            html, final, kind = fp.fetch(page, 500000)
            if "html" not in kind.lower() and "xml" not in kind.lower():
                continue
            html = html.decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            continue
        tried += 1
        for url in pictures(html, final)[:10]:
            dims = fp.good(url)
            if dims:
                return {
                    "name": name, "site": site, "image": url,
                    "width": dims[0], "height": dims[1], "page": page,
                }
    return {"name": name, "site": site, "error": f"tried {tried} pages"}


def main():
    db = site_db.connect()
    rows = db.execute(
        "SELECT name, website FROM supplier WHERE website <> '' AND photo_url = '' "
        "AND area NOT IN ('flights','bed-and-breakfast') ORDER BY name"
    ).fetchall()
    print("hotels without a picture:", len(rows))
    with ThreadPoolExecutor(max_workers=8) as pool:
        out = list(pool.map(one, rows))
    json.dump(out, open("/tmp/photos4.json", "w"), indent=1)
    ok = [o for o in out if o.get("image")]
    print(f"found: {len(ok)} | still without: {len(out) - len(ok)}")
    for o in ok:
        print(f"  OK   {o['name'][:36]:<36} {o['width']}x{o['height']} {o['image'][:66]}")
    for o in out:
        if not o.get("image"):
            print(f"  MISS {o['name'][:36]:<36} {o['error']}")


if __name__ == "__main__":
    main()
