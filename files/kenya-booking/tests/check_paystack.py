"""Check your Paystack card-payment settings from .env, without charging anyone.

    python tests/check_paystack.py

It proves the secret key is real by asking Paystack for the account balance.
No transaction is started, so no card is charged and no money moves.

A key starting with ``sk_test_`` takes test cards on Paystack's test page and
never moves real money; ``sk_live_`` takes real cards. Start with test.
"""

import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402  (loads .env)


def mask(value, keep=8):
    if not value:
        return "(empty)"
    return value[:keep] + "…" + f" ({len(value)} characters)"


def public_problem(url):
    """Why Paystack could not reach this address, or None if it looks fine."""
    if not url:
        return "SITE_URL is empty, so the callback would fall back to this machine."
    if "localhost" in url or "127.0.0.1" in url:
        return (
            "SITE_URL points at this machine. Paystack sends the guest back to "
            "that address and posts the webhook there, and it can only reach a "
            "public https address."
        )
    if not url.startswith("https://"):
        return "SITE_URL must start with https:// for Paystack to call it back."
    return None


def main():
    script = app.PAYSTACK_SECRET_KEY
    site_url = (os.environ.get("SITE_URL") or "").strip()

    print("Card payment settings from .env")
    print(f"  mode        : {'test' if script.startswith('sk_test_') else 'live' if script.startswith('sk_live_') else 'not set'}")
    print(f"  secret key  : {mask(script)}")
    print(f"  SITE_URL    : {site_url or '(empty)'}")
    print(f"  webhook URL : {app.public_url('/payments/paystack')}")
    print(f"  return URL  : {app.public_url('/pay/<reference>/card/return')}")

    if not app.paystack_ready():
        print("\nFAIL: PAYSTACK_SECRET_KEY is not filled in, so the card button")
        print("      stays hidden and no card can be taken.")
        print("      paystack.com -> Settings -> API Keys & Webhooks -> Secret Key.")
        print("      Paste it into .env as PAYSTACK_SECRET_KEY=sk_test_... then")
        print("      restart the site and run this check again.")
        return 1

    if not script.startswith("sk_test_") and not script.startswith("sk_live_"):
        print("\nWARNING: the key does not look like a Paystack secret key")
        print("         (they start with sk_test_ or sk_live_).")

    problem = public_problem(site_url)
    if problem:
        print(f"\nWARNING: {problem}")
        print("         Until that changes, a guest can still reach Paystack's")
        print("         card page, but the return trip and the webhook fail, so")
        print("         the booking would not mark itself paid.")

    print("\nAsking Paystack to confirm the key…")
    # Go through the site's own Paystack call, so this checks the same request
    # the card button makes — headers included, not just the key.
    try:
        body = app._paystack_request("/balance")
    except RuntimeError as exc:
        print(f"FAIL: {exc}")
        text = str(exc)
        if "401" in text:
            print("      The secret key was rejected. Copy it again from")
            print("      Paystack -> Settings -> API Keys & Webhooks. Test keys")
            print("      only work while the dashboard is in test mode.")
        elif "1010" in text:
            print("      Paystack's firewall refused this machine. The site's own")
            print("      headers should prevent that; check its internet route.")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: could not reach Paystack: {exc}")
        print("      Check this machine's internet connection and try again.")
        return 1

    if not body.get("status"):
        print(f"FAIL: Paystack refused the request: {body}")
        return 1

    print("PASS: the key works.")
    for row in body.get("data") or []:
        print(f"      balance {row.get('currency')}: {row.get('balance')}")
    if script.startswith("sk_test_"):
        print("\nThis is a TEST key: Paystack's page takes test card 4084 0840 8408 4081,")
        print("any future expiry and any CVV, and no money moves. Swap in the live")
        print("key when you are ready to take real cards.")
    print("\nNext: paste the webhook URL above into Paystack -> Settings ->")
    print("API Keys & Webhooks -> Webhook URL, then pay one real booking as a test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
