#!/usr/bin/env python3
"""Send one real M-Pesa sandbox prompt and watch the callback land.

This drives the same route a customer uses (`POST /pay/<ref>/mpesa` on the
running site), so what it proves is the whole path: site → Daraja → Safari­com
pushes to the phone → Daraja posts the result to MPESA_CALLBACK_URL → the site
marks the deposit paid.

Usage:
    .venv/bin/python tests/mpesa_e2e.py --phone 0712 345 678
    .venv/bin/python tests/mpesa_e2e.py --phone 0712345678 --reference SSK-...
    .venv/bin/python tests/mpesa_e2e.py --preflight-only        # no prompt sent

Results on the sandbox are honest, not guaranteed: with the sandbox shortcode
(174379) the prompt often never reaches a real handset, and Safaricom then
answers 1037 ("no response"). A 1037/1032 still proves the callback arrived; only
ResultCode 0 proves money moved.

By default the booking is left exactly as it was found (status, receipt, notes)
and the payment rows this run created are deleted. Use --keep to leave the
payment on the booking.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb
except ImportError:  # pragma: no cover - only when deps are missing
    sys.exit("psycopg is not installed. Run: .venv/bin/pip install -r requirements.txt")

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_URL = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:3000")
CALLBACK_TIMEOUT = 240  # Safaricom keeps the prompt open for 1-3 minutes.


def env_value(key: str) -> str:
    path = os.path.join(APP_DIR, ".env")
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return ""


def connect():
    url = env_value("DATABASE_URL") or os.environ.get("DATABASE_URL", "")
    if not url:
        sys.exit("DATABASE_URL is empty in .env")
    return psycopg.connect(url, row_factory=dict_row, autocommit=True)


def normalise_phone(raw: str) -> str:
    digits = "".join(ch for ch in raw if ch.isdigit())
    if digits.startswith("254"):
        return digits
    if digits.startswith("0"):
        return "254" + digits[1:]
    if len(digits) == 9:
        return "254" + digits
    return digits


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D102
        return None


def callback_check(callback_url: str) -> tuple[bool, str]:
    """Prove Safaricom's POST will reach the site, without a payment."""
    if not callback_url:
        return False, "MPESA_CALLBACK_URL is empty"
    request = urllib.request.Request(
        callback_url,
        data=b"{}",
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Calito-e2e-check/1.0",
            "ngrok-skip-browser-warning": "1",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            body = response.read().decode("utf-8", "replace")[:200]
            return response.status == 200, f"HTTP {response.status} {body}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code} {exc.read().decode('utf-8', 'replace')[:200]}"
    except Exception as exc:  # noqa: BLE001 - report, never crash
        return False, f"{type(exc).__name__}: {exc}"


def post_prompt(reference: str, phone: str) -> tuple[int, str, str]:
    data = urllib.parse.urlencode({"phone": phone}).encode()
    request = urllib.request.Request(
        f"{BASE_URL}/pay/{urllib.parse.quote(reference)}/mpesa",
        data=data,
        method="POST",
        headers={"User-Agent": "Calito-e2e/1.0"},
    )
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=60) as response:
            return response.status, response.headers.get("Location", ""), ""
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        first_error = ""
        marker = 'alert alert-error'
        if marker in body:
            chunk = body.split(marker, 1)[1]
            first_error = " ".join(
                part.strip() for part in chunk.split("</p>")[0].split(">")[1:]
            ).strip()
        return exc.code, exc.headers.get("Location", ""), first_error or body[:200]


def latest_attempt(conn, reference: str):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM site_payment WHERE reference = %s ORDER BY id DESC LIMIT 1",
            (reference,),
        )
        return cur.fetchone()


def customer_view(reference: str) -> str:
    """What the waiting page polls — the customer's own view of the result."""
    try:
        with urllib.request.urlopen(
            f"{BASE_URL}/pay/{urllib.parse.quote(reference)}/status", timeout=10
        ) as response:
            payload = json.load(response)
        return f"{payload.get('status')} — {payload.get('message', '')}"
    except Exception as exc:  # noqa: BLE001
        return f"(status endpoint unavailable: {type(exc).__name__})"


def pick_reference(conn) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT reference FROM booking "
            "WHERE deposit_status <> 'paid' AND deposit_kes IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 1"
        )
        row = cur.fetchone()
    if row is None:
        sys.exit("No unpaid booking with a deposit to test against.")
    return row["reference"]


def snapshot_booking(conn, reference: str):
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM booking WHERE reference = %s", (reference,))
        return cur.fetchone()


def restore_booking(conn, row) -> None:
    if row is None:
        return
    columns = [key for key in row if key != "id"]
    assignments = ", ".join(f"{name} = %s" for name in columns)
    # jsonb columns come back as dict/list and need wrapping to go back in.
    values = [
        Jsonb(row[name]) if isinstance(row[name], (dict, list)) else row[name]
        for name in columns
    ]
    with conn.cursor() as cur:
        cur.execute(
            f"UPDATE booking SET {assignments} WHERE id = %s", (*values, row["id"])
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", help="Safaricom number that should get the prompt")
    parser.add_argument("--reference", help="Booking reference (default: newest unpaid)")
    parser.add_argument("--wait", type=int, default=CALLBACK_TIMEOUT,
                        help="seconds to wait for the callback (default %(default)s)")
    parser.add_argument("--keep", action="store_true",
                        help="leave the payment on the booking instead of undoing it")
    parser.add_argument("--preflight-only", action="store_true",
                        help="check credentials, booking and callback reachability only")
    args = parser.parse_args()

    callback_url = env_value("MPESA_CALLBACK_URL")
    shortcode = env_value("MPESA_SHORTCODE")
    environment = env_value("MPESA_ENV") or "sandbox"

    print(f"site        : {BASE_URL}")
    print(f"environment : {environment} (shortcode {shortcode or 'MISSING'})")
    print(f"callback    : {callback_url or 'MISSING'}")

    if not shortcode or not env_value("MPESA_PASSKEY"):
        print("FAIL: no Daraja credentials in .env — the site would send no prompt.")
        return 2

    ok, detail = callback_check(callback_url)
    print(f"callback reachable: {'yes' if ok else 'NO'} — {detail}")
    if not ok:
        print("FAIL: Safaricom could not post the result here, so nothing would confirm.")
        return 2

    conn = connect()
    reference = args.reference or pick_reference(conn)
    booking = snapshot_booking(conn, reference)
    if booking is None:
        print(f"FAIL: no booking {reference}")
        return 2
    print(
        f"booking     : {reference} — deposit KES {booking['deposit_kes']}, "
        f"status {booking['deposit_status']}"
    )
    if booking["deposit_status"] == "paid":
        print("FAIL: that booking is already marked paid; pick another with --reference.")
        return 2
    if args.preflight_only:
        print("\nPre-flight only: nothing was sent. Add --phone to send one prompt.")
        return 0
    if not args.phone:
        print("FAIL: --phone is required to send a prompt.")
        return 2

    phone = normalise_phone(args.phone)
    if not re.fullmatch(r"254(7|1)\d{8}", phone):
        print(f"FAIL: {phone!r} is not a Safaricom number (expected 2547…/2541…).")
        return 2

    with conn.cursor() as cur:
        cur.execute("SELECT coalesce(max(id), 0) AS top FROM site_payment")
        top_payment_id = cur.fetchone()["top"]

    print(f"\nSending the prompt to {phone} for KES {booking['deposit_kes']:,} …")
    status, location, error = post_prompt(reference, phone)
    if status not in (200, 302, 303) or "/pay/" not in (location or ""):
        print(f"FAIL: the site did not start a payment (HTTP {status}). {error}")
        return 1
    print(f"site accepted it (HTTP {status} → {location or 'pay page'})")

    attempt = latest_attempt(conn, reference)
    if attempt is None:
        print("FAIL: no payment row was recorded.")
        return 1
    if attempt["mode"] != "live":
        print(f"FAIL: the attempt is in {attempt['mode']} mode — no real prompt was sent.")
        return 1
    checkout_id = attempt["checkout_request_id"] or ""
    print(f"checkout id : {checkout_id or 'MISSING'}")
    print(f"waiting up to {args.wait}s for Safaricom's callback…\n")

    started = time.time()
    seen = (attempt["status"], attempt["result_code"])
    final = attempt
    while time.time() - started < args.wait:
        time.sleep(3)
        final = latest_attempt(conn, reference)
        state = (final["status"], final["result_code"])
        if state != seen:
            elapsed = int(time.time() - started)
            print(f"  +{elapsed:>3}s  status={final['status']} "
                  f"code={final['result_code']} desc={final['result_desc']!r}")
            seen = state
        if final["status"] in ("paid", "failed"):
            break
    else:
        print(f"  no callback within {args.wait}s (payment row still "
              f"{final['status']!r}).")

    elapsed = int(time.time() - started)
    print("\n--- result")
    print(f"status      : {final['status']}")
    print(f"result code : {final['result_code']} ({final['result_desc']})")
    print(f"receipt     : {final['receipt'] or '(none)'}")
    print(f"customer saw: {customer_view(reference)}")
    print(f"elapsed     : {elapsed}s")

    booking_after = snapshot_booking(conn, reference)
    print(f"booking now : deposit {booking_after['deposit_status']}, "
          f"mpesa_receipt {booking_after['mpesa_receipt'] or '(none)'}")

    if final["status"] == "paid":
        print("\nPASS: the callback settled the payment end to end.")
    elif final["status"] == "failed":
        print("\nThe callback arrived and was recorded — the path works; "
              "Safaricom reported the payment itself as unsuccessful.")
    else:
        print("\nThe prompt was accepted but no result came back. Check the tunnel "
              "log and Daraja's dashboard before assuming the site is at fault.")

    if args.keep:
        print("\nLeft the payment on the booking (--keep).")
        return 0 if final["status"] == "paid" else 1

    restore_booking(conn, booking)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM site_payment WHERE id > %s AND reference = %s",
                    (top_payment_id, reference))
        deleted = cur.rowcount
    print(f"\nUndone: booking {reference} restored to "
          f"{booking['deposit_status']}, {deleted} payment row(s) removed.")
    print("A receipt email and any audit-log rows from this run are left in place "
          "on purpose — they are history, not state.")
    return 0 if final["status"] == "paid" else 1


if __name__ == "__main__":
    sys.exit(main())
