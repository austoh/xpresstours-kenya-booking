"""Check your M-Pesa Daraja settings from .env, without taking any money.

    python tests/check_mpesa.py

It asks Safaricom for an access token, which proves your Consumer Key and
Secret are right and that this machine can reach Daraja. No STK push is sent,
so no customer is charged and nothing is debited.
"""

import os
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402  (loads .env)


def mask(value, keep=6):
    if not value:
        return "(empty)"
    return value[:keep] + "…" + f" ({len(value)} characters)"


def explain(exc):
    text = str(exc)
    if "401" in text or "Unauthorized" in text or "Invalid" in text:
        return (
            "Safaricom rejected the Consumer Key/Secret. Copy them again from "
            "Daraja → My Apps → your app → Keys. Sandbox keys do not work in "
            "production and vice versa, so check MPESA_ENV matches the keys."
        )
    if "403" in text:
        return (
            "The app isn't allowed to use this API. In Daraja, open your app and "
            "make sure the 'Lipa Na M-Pesa' / 'M-Pesa Express' product is added."
        )
    if "timed out" in text or "Network is unreachable" in text:
        return "This machine can't reach Safaricom. Check the internet connection."
    return "Raw error above."


def main():
    config = app.mpesa_config()
    base = app.mpesa_base_url()

    print("M-Pesa settings from .env")
    print(f"  environment : {config['env']}  ({base})")
    print(f"  consumer key: {mask(config['key'])}")
    print(f"  secret      : {mask(config['secret'], 4)}")
    print(f"  shortcode   : {config['shortcode'] or '(empty)'}")
    print(f"  passkey     : {mask(config['passkey'], 4)}")
    print(f"  callback    : {config['callback'] or '(uses this site address automatically)'}")
    print(f"  txn type    : {config['txn_type']}")

    missing = [
        name
        for name, value in [
            ("MPESA_CONSUMER_KEY", config["key"]),
            ("MPESA_CONSUMER_SECRET", config["secret"]),
            ("MPESA_SHORTCODE", config["shortcode"]),
            ("MPESA_PASSKEY", config["passkey"]),
        ]
        if not value
    ]

    print()
    if missing:
        print("Not ready yet — still empty in .env: " + ", ".join(missing))
        print("Until these are filled the site stays in test mode (no real money).")
        return 1

    if config["env"] == "sandbox" and config["shortcode"] != "174379":
        print("Note: sandbox expects shortcode 174379 for Lipa na M-Pesa.")
    if config["env"] == "production" and config["shortcode"] == "174379":
        print("Warning: 174379 is Safaricom's TEST shortcode — production needs your own.")

    if config["callback"] and not config["callback"].startswith("https://"):
        print("Warning: the callback must be a public HTTPS address, or Safaricom")
        print("         cannot tell your site that a payment succeeded.")

    print("Asking Safaricom for an access token…")
    try:
        token = app.mpesa_token()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:300]
        print(f"\nFAILED: HTTP {exc.code}\n{body}\n")
        print(explain(f"{exc.code} {body}"))
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"\nFAILED: {exc}\n")
        print(explain(exc))
        return 1

    print(f"\nSuccess — the keys are valid and Safaricom is reachable.")
    print(f"Access token received ({len(token)} characters).")
    print("\nNext: deploy the site on a public HTTPS address, put that address plus")
    print("/mpesa/callback into MPESA_CALLBACK_URL, then try one real deposit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
