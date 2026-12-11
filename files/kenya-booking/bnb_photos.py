"""Collect candidate pictures for the B&B cards and build contact sheets.

Run it with a slice:  .venv/bin/python bnb_photos.py 0 13
Each run writes /tmp/bnb/sheet<N>.jpg and a JSON of the candidates it used.
A picture has to be big enough to fill a card, and room or property words in
the address or the alt text push it up; logo, food and animal words push it
down, so the top of each list is worth looking at first.
"""

import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw

SITES = [
    ("AFRALTI Guest House", "https://www.afralti.org/hospitality/accomodation/"),
    ("Adventist LMS Guest House", "https://lmsguesthouse.com/"),
    ("CHAK Guest House", "https://www.chakguesthouse.org/"),
    ("Karen Gables", "https://karengables.com/"),
    ("Manzili House", "https://manzilihouse.com/"),
    ("Venia Place", "https://www.veniaplace.com/"),
    ("Amkia Villas Diani", "https://amkiadiani.com/"),
    ("Damaris Boutique Estate", "https://damarisestate.com/"),
    ("Mei Place Apartments", "http://www.meiplaceapartments.com/"),
    ("Tamarind Village", "https://www.tamarindvillage.co.ke/"),
    ("Jambo House", "https://www.jambohouse.com/"),
    ("Subira House", "https://www.subirahouse.com/"),
    ("The Kasbah Lamu", "https://www.kasbah-lamu.com/"),
    ("Maji Moto Maasai Cultural Camp", "https://www.majimotomaasaicamp.com/accommodation"),
    ("Mara Empiris Safari Camp", "https://maraempiris.com/"),
    ("Kilima Gardens", "https://www.kilimagardens.com/stay"),
    ("Ukiyo House", "https://ukiyohouse.com/"),
    ("Uncle Bob's", "https://www.unclebobsny.com/"),
    ("Bunduz Camp, Champagne Ridge", "https://www.bunduz.com/camps/glamping/"),
    ("Golf View Serviced & Furnished Apartments", "https://www.golfviewapartments.co.ke/"),
    ("Ngong 3-bedroom house with pool", "https://www.instagram.com/reel/DgvP2v8Nj-u/"),
    ("Roma Courts Serviced Apartments", "https://romacourts.com/"),
    ("Yaya Hotel & Apartments", "https://yaya-apartments.com/"),
    ("Elwai Visitor Centre", "https://elwaicentre.co.ke/"),
    ("Fina Gardens Resort", "https://finagardensresort.co.ke/"),
    ("Naipanoi Resort", "https://naipanoiresort.co.ke/"),
]

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,image/jpeg,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}

GOOD_WORDS = (
    "room", "suite", "bedroom", "bed", "tent", "cottage", "villa", "house",
    "pool", "garden", "terrace", "veranda", "balcony", "lounge", "interior",
    "accommodation", "stay", "apartment", "banda", "exterior", "view",
)
BAD_WORDS = (
    "logo", "icon", "favicon", "sprite", "badge", "avatar", "payment", "visa",
    "mastercard", "tripadvisor", "booking.com", "whatsapp", "facebook",
    "instagram", "twitter", "linkedin", "banner-ad", "qrcode", "qr-code",
)
ROOM_PAGE = re.compile(r"(room|accommodation|accomodation|stay|suite|gallery|our-rooms|apartments|villas)", re.I)
IMG_RE = re.compile(r"https?://[^\"'\s>]+?\.(?:jpe?g|png|webp)(?:\?[^\"'\s>]*)?", re.I)


def fetch(url, limit=1_500_000, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(limit), resp.geturl(), resp.headers.get("Content-Type", "")


def page(url):
    try:
        raw, final, kind = fetch(url)
    except Exception:
        return "", url
    if "html" not in kind and b"<html" not in raw[:2000].lower():
        return "", url
    return raw.decode("utf-8", "ignore"), final


def score(url, alt=""):
    text = (url + " " + alt).lower()
    value = 0
    for word in GOOD_WORDS:
        if word in text:
            value += 2
    for word in BAD_WORDS:
        if word in text:
            value -= 6
    if re.search(r"-\d{2,4}x\d{2,4}\.(jpe?g|png|webp)", url):
        value += 1  # a WordPress resized copy, usually a content picture
    return value


def page_images(html, base):
    found = []
    for match in IMG_RE.finditer(html):
        found.append(urllib.parse.urljoin(base, match.group(0)))
    for match in re.finditer(r'(?:src|data-src|data-bg|content)="([^"]+\.(?:jpe?g|png|webp)[^"]*)"', html, re.I):
        found.append(urllib.parse.urljoin(base, match.group(1)))
    for match in re.finditer(r"background-image:\s*url\(['\"]?([^'\")]+)", html, re.I):
        found.append(urllib.parse.urljoin(base, match.group(1)))
    out, seen = [], set()
    for url in found:
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(url)
    return out


def extra_pages(html, base, limit=2):
    links, seen = [], set()
    for match in re.finditer(r'href="([^"#]+)"', html):
        href = urllib.parse.urljoin(base, match.group(1))
        if urllib.parse.urlparse(href).netloc != urllib.parse.urlparse(base).netloc:
            continue
        if not ROOM_PAGE.search(href):
            continue
        if href in seen:
            continue
        seen.add(href)
        links.append(href)
    return links[:limit]


def load(url):
    """The picture itself, or None when it is too small or will not come."""
    try:
        raw, _, kind = fetch(url, limit=4_000_000, timeout=20)
    except Exception:
        return None
    if len(raw) < 12_000:
        return None
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        return None
    if img.width < 800 or img.height < 500:
        return None
    return img.convert("RGB")


def run(start, stop):
    out_dir = "/tmp/bnb"
    os.makedirs(out_dir, exist_ok=True)
    picks = {}
    tiles = []
    for name, url in SITES[start:stop]:
        html, final = page(url)
        if not html:
            print("no page", name)
            continue
        candidates = page_images(html, final)
        for link in extra_pages(html, final):
            more, where = page(link)
            candidates += page_images(more, where)
        ranked = sorted({c for c in candidates}, key=lambda c: -score(c))
        kept = 0
        for candidate in ranked:
            if kept >= 4:
                break
            if score(candidate) < -4:
                continue
            img = load(candidate)
            if img is None:
                continue
            kept += 1
            thumb = img.copy()
            thumb.thumbnail((380, 260))
            path = f"{out_dir}/{len(tiles):03d}.jpg"
            thumb.save(path, "JPEG", quality=82)
            tiles.append((len(tiles), name, candidate, path))
            picks.setdefault(name, []).append(candidate)
        print(name, "kept", kept)
    cols = 4
    rows = max(1, (len(tiles) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * 400, rows * 300), "white")
    draw = ImageDraw.Draw(sheet)
    for index, name, candidate, path in tiles:
        thumb = Image.open(path)
        x, y = (index % cols) * 400 + 8, (index // cols) * 300 + 8
        sheet.paste(thumb, (x, y))
        draw.text((x, y + thumb.height + 4), f"{index}. {name[:26]}", fill="black")
    sheet_path = f"{out_dir}/sheet{start}.jpg"
    sheet.save(sheet_path, "JPEG", quality=85)
    with open(f"{out_dir}/picks{start}.json", "w") as handle:
        json.dump({str(i): {"name": n, "url": u} for i, n, u, _ in tiles}, handle, indent=1)
    print("sheet", sheet_path, "tiles", len(tiles))


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]))
