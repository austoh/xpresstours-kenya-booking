"""A live check of a property's own website for the room price it shows today.

The desk starts every quote from our own rate book. This module adds one more
thing beside that figure: what the property's own page says right now, on the
day it was read, with the address it was read from. It never changes a price in
the rate book and it never puts a figure on a guest's bill. A person reads it
and decides.

Why it is cautious:

* Many hotel pages are drawn by the browser, so the file we fetch holds no
  price. When the page has no figure we can point to, the check says so
  (``no-price``) instead of guessing one.
* Some sites refuse a server (``blocked``) or do not answer (``error``). That is
  recorded too, because "we could not read it" is a fact worth keeping.
* A figure is only trusted when a currency mark and the word "night" are close
  together in the page. Everything else is kept as a snippet for a person to
  read, never as a number.

One row per property lives in ``live_rate``, so the page shows the last check
and the day it was made.
"""

from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import sys
from datetime import datetime, timezone
from html import unescape

TIMEOUT = 8
MAX_BYTES = 600_000
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)

# A currency mark, then a number, near the word "night". The number may carry
# commas or a decimal part. Nothing else counts as a price.
PRICE = re.compile(
    r"(?:KES|KSh|Ksh|Kshs|US\$|USD|\$)\s?([0-9][0-9,]{2,9}(?:\.[0-9]{2})?)", re.I
)
NIGHT_WORDS = ("a night", "per night", "/night", "nightly", "per person per night", "pppn")

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_rate (
    supplier_id UUID PRIMARY KEY REFERENCES supplier(id) ON DELETE CASCADE,
    status      TEXT NOT NULL,
    amount      NUMERIC(12,2),
    currency    TEXT,
    basis       TEXT,
    snippet     TEXT,
    source_url  TEXT,
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def ensure(db) -> None:
    db.execute(SCHEMA)
    db.commit()


def _text_of(html: str) -> str:
    """The words a person would see: no scripts, no styles, no tags."""
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = unescape(html)
    return re.sub(r"[ \t\r\f\v]+", " ", html)


def _currency(mark: str) -> str:
    mark = mark.upper().replace("US$", "USD").replace("$", "USD")
    return "USD" if mark.startswith(("USD", "$")) else "KES"


def find_price(html: str) -> dict:
    """The first figure in the page that sits next to the word "night"."""
    text = _text_of(html)
    for match in PRICE.finditer(text):
        around = text[max(0, match.start() - 90): match.end() + 90].lower()
        if not any(word in around for word in NIGHT_WORDS):
            continue
        raw = match.group(1).replace(",", "")
        try:
            amount = float(raw)
        except ValueError:
            continue
        if amount < 500:  # a bar bill, not a room
            continue
        return {
            "amount": amount,
            "currency": _currency(match.group(0)[: match.group(0).find(match.group(1))].strip()),
            "basis": "per night" if "per person" not in around else "per person, per night",
            "snippet": re.sub(r"\s+", " ", text[max(0, match.start() - 70): match.end() + 70]).strip(),
        }
    return {}


def fetch(url: str) -> tuple[str, str]:
    """(html, '') on success, ('', note) when the page could not be read."""
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(MAX_BYTES).decode(charset, "replace"), ""
    except urllib.error.HTTPError as exc:
        return "", f"The site answered {exc.code}"
    except urllib.error.URLError as exc:
        # A property whose certificate has lapsed still has a public page.
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            return "", f"The site did not answer ({exc.reason})"
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=context) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read(MAX_BYTES).decode(charset, "replace"), ""
        except Exception as inner:  # noqa: BLE001
            return "", f"The site did not answer ({type(inner).__name__})"
    except Exception as exc:  # noqa: BLE001 - a slow or broken page is a result
        return "", f"The page could not be read ({type(exc).__name__})"


def pages(url: str) -> list[str]:
    """The pages worth reading: the one on file, then the places a rate lives."""
    parts = urllib.parse.urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    out = [url]
    for path in ("/", "/rates", "/rates-and-seasons", "/accommodation", "/rooms", "/stay"):
        candidate = root + path
        if candidate not in out:
            out.append(candidate)
    return out[:6]


def check(url: str) -> dict:
    """Read one page and say what it shows."""
    url = (url or "").strip()
    if not url:
        return {"status": "no-site", "note": "No website on file"}
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    last_note = ""
    read_any = False
    for page in pages(url):
        html, note = fetch(page)
        if not html:
            last_note = note
            continue
        read_any = True
        found = find_price(html)
        if found:
            return {
                "status": "ok",
                "note": "Read from the property's own page",
                "source_url": page,
                **found,
            }
        last_note = "The page holds no room price a person can point to"
    # A site that answered at all gets the honest answer: its pages hold no
    # figure we can read. Only a site that refused us, or never answered, is
    # recorded as blocked or in error.
    if read_any:
        return {
            "status": "no-price",
            "note": "The pages hold no room price a person can point to",
            "source_url": url,
        }
    blocked = "answered 403" in last_note or "answered 429" in last_note
    return {
        "status": "blocked" if blocked else "error",
        "note": last_note or "The site did not answer",
        "source_url": url,
    }


def save(db, supplier_id, result: dict) -> None:
    ensure(db)
    db.execute(
        "INSERT INTO live_rate (supplier_id, status, amount, currency, basis, snippet,"
        " source_url, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (supplier_id) DO UPDATE SET status = EXCLUDED.status,"
        " amount = EXCLUDED.amount, currency = EXCLUDED.currency,"
        " basis = EXCLUDED.basis, snippet = EXCLUDED.snippet,"
        " source_url = EXCLUDED.source_url, checked_at = EXCLUDED.checked_at",
        (
            supplier_id,
            result.get("status"),
            result.get("amount"),
            result.get("currency"),
            result.get("basis"),
            result.get("snippet"),
            result.get("source_url"),
            datetime.now(timezone.utc),
        ),
    )
    db.commit()


def check_supplier(db, row) -> dict:
    result = check(row["website"])
    save(db, row["id"], result)
    return result


def rows(db, limit: int = 400) -> list[dict]:
    """Every property with a website, with its last live check beside our rate."""
    ensure(db)
    fetched = db.execute(
        "SELECT s.id, s.name, s.kind, s.area, s.bnb_area, s.website, s.rate_amount,"
        " s.rate_currency, s.rate_basis, l.status, l.amount, l.currency, l.basis,"
        " l.snippet, l.source_url, l.checked_at"
        " FROM supplier s LEFT JOIN live_rate l ON l.supplier_id = s.id"
        " WHERE s.website IS NOT NULL AND s.website <> ''"
        " ORDER BY (l.checked_at IS NULL) DESC, l.checked_at NULLS FIRST, s.name"
        f" LIMIT {int(limit)}"
    ).fetchall()
    return [dict(row) for row in fetched]


def read_all(db, limit: int | None = None, skip_today: bool = False) -> dict:
    """Read every property page on file and keep what each one shows today.

    ``skip_today`` leaves alone anything already read since midnight, so a job
    that runs more than once a day does not knock on the same door twice.
    """
    ensure(db)
    sql = (
        "SELECT s.id, s.name, s.website FROM supplier s"
        " LEFT JOIN live_rate l ON l.supplier_id = s.id"
        " WHERE s.website IS NOT NULL AND s.website <> ''"
    )
    if skip_today:
        sql += " AND (l.checked_at IS NULL OR l.checked_at < date_trunc('day', now()))"
    sql += " ORDER BY l.checked_at NULLS FIRST, s.name"
    if limit:
        sql += f" LIMIT {int(limit)}"
    waiting = db.execute(sql).fetchall()

    counts = {"checked": 0, "ok": 0, "no-price": 0, "blocked": 0, "error": 0, "no-site": 0}
    found = []
    for row in waiting:
        result = check_supplier(db, row)
        counts["checked"] += 1
        status = result.get("status") or "error"
        counts[status] = counts.get(status, 0) + 1
        if status == "ok":
            found.append(
                {
                    "name": row["name"],
                    "amount": result.get("amount"),
                    "currency": result.get("currency"),
                    "basis": result.get("basis"),
                }
            )
    return {"counts": counts, "found": found}


def one(db, supplier_id) -> dict | None:
    ensure(db)
    row = db.execute(
        "SELECT s.id, s.name, s.website, l.status, l.amount, l.currency, l.basis,"
        " l.snippet, l.source_url, l.checked_at"
        " FROM supplier s LEFT JOIN live_rate l ON l.supplier_id = s.id"
        " WHERE s.id = ?",
        (supplier_id,),
    ).fetchone()
    return dict(row) if row else None


def main(argv: list[str] | None = None) -> int:
    """Read the property pages from the command line, as the nightly job does."""
    import argparse

    import env_file
    import site_db

    env_file.load()  # cron passes no environment; DATABASE_URL comes from .env

    parser = argparse.ArgumentParser(
        description="Read each property's own page and record the room price it shows."
    )
    parser.add_argument(
        "--limit", type=int, default=0,
        help="read only this many pages (default: all of them)",
    )
    parser.add_argument(
        "--skip-today", action="store_true",
        help="leave alone any property already read since midnight",
    )
    args = parser.parse_args(argv)

    try:
        db = site_db.connect()
    except site_db.StoreUnavailable as exc:
        print(f"live_rates: no database: {exc}", file=sys.stderr)
        return 1

    try:
        result = read_all(db, limit=args.limit or None, skip_today=args.skip_today)
        db.commit()
    finally:
        db.close()

    counts = result["counts"]
    print(
        f"live check: {counts['checked']} page(s) read — "
        f"{counts['ok']} with a price, {counts['no-price']} without, "
        f"{counts['blocked']} blocked, {counts['error']} unanswered"
    )
    for row in result["found"]:
        print(f"  {row['name']}: {row['currency']} {row['amount']:,.0f} {row['basis']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
