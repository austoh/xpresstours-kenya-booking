"""Render the booking alert, the guest acknowledgement and the receipts.

    python tests/preview_emails.py

Writes .txt and .html for each email to /tmp/email_preview/ so the wording and
layout can be read (and opened in a browser) before real mail goes out.
"""

import os
import pathlib
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402  (loads .env)

OUT = pathlib.Path("/tmp/email_preview")
OUT.mkdir(parents=True, exist_ok=True)

VALUES = {
    "service": "package",
    "package_slug": "maasai-mara",
    "package_name": "Maasai Mara Safari",
    "full_name": "Achieng Oduor",
    "email": "achieng@example.com",
    "phone": "+254 712 345 678",
    "country": "Kenya",
    "pickup_point": "Nairobi hotel or residence",
    "room_type": "No preference",
    "travel_date": "2026-12-10",
    "adults": 2,
    "children": 1,
    "residency": "resident",
    "total_kes": 86520,
    "total_usd": 1926,
    "promo_code": "MARA5K",
    "notes": "One vegetarian guest.\nPlease call before 6pm.",
}

BOOKING = {
    "reference": "SSK-261126-Q08R",
    "full_name": "Achieng Oduor",
    "email": "achieng@example.com",
    "phone": "+254 712 345 678",
    "package_name": "Maasai Mara Safari",
    "travel_date": "2026-12-10",
    "adults": 2,
    "children": 1,
    "residency": "resident",
    "total_kes": 86520,
    "total_usd": 1926,
    "total_minor": 8652000,
}


class Captured:
    """Stands in for smtplib.SMTP and keeps the message instead of sending it."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, **kwargs):
        pass

    def login(self, user, password):
        pass

    def send_message(self, message):
        Captured.last = message


def save(name, message):
    plain = message.get_body(("plain",)).get_content()
    html = message.get_body(("html",)).get_content()
    (OUT / f"{name}.txt").write_text(plain, encoding="utf-8")
    (OUT / f"{name}.html").write_text(html, encoding="utf-8")
    print(f"\n===== {name} =====")
    print(f"Subject: {message['Subject']}")
    print(f"To: {message['To']}   From: {message['From']}")
    print("-" * 70)
    print(plain)


def check_escaping():
    """Whatever a customer types is text, never markup."""
    nasty = dict(
        VALUES,
        full_name="Achieng<script>alert(1)</script>",
        notes="<b>bold</b> request",
    )
    _, _, alert_html = app.build_booking_email(
        nasty, "SSK-TEST", "https://bookings.example.com/"
    )
    _, _, ack_html = app.build_customer_acknowledgement(
        nasty, "SSK-TEST", "https://bookings.example.com/", 25960
    )
    for name, page in (("booking alert", alert_html), ("acknowledgement", ack_html)):
        assert "&lt;script&gt;" in page, f"{name}: customer name was not escaped"
        assert "<script>" not in page, f"{name}: raw markup from a customer got through"
    print("escaping ok: customer text cannot inject HTML in either email")


def main():
    check_escaping()

    subject, text, html = app.build_booking_email(
        VALUES, "SSK-261126-Q08R", "https://bookings.example.com/"
    )
    print("===== booking_alert =====")
    print(f"Subject: {subject}")
    print("-" * 70)
    print(text)
    (OUT / "booking_alert.txt").write_text(text, encoding="utf-8")
    (OUT / "booking_alert.html").write_text(html, encoding="utf-8")

    app.notify_recipients = lambda: ["calitoshots@gmail.com"]
    app.smtp_settings = lambda: {
        "host": "127.0.0.1",
        "port": 1025,
        "tls": "none",
        "user": "calitoshots@gmail.com",
        "password": "not-the-placeholder",
        "sender": f"{app.BRAND} Bookings <calitoshots@gmail.com>",
    }
    app.site_bookings.find = lambda _db, _ref: BOOKING
    app.get_db = lambda: None
    app.smtplib.SMTP = Captured

    app.send_customer_acknowledgement(
        VALUES, "SSK-261126-Q08R", "https://bookings.example.com/"
    )
    save("customer_acknowledgement", Captured.last)

    for name, args in (
        ("team_deposit", ("SSK-261126-Q08R", 25960, "DEMO0027", "0712345678")),
        ("team_balance", ("SSK-261126-Q08R", 60560, "DEMO0028", "0712345678", "balance")),
        ("customer_receipt", ("SSK-261126-Q08R", 25960, "DEMO0027", "0712345678")),
        ("customer_balance_receipt", ("SSK-261126-Q08R", 60560, "DEMO0028", "0712345678", "balance")),
    ):
        ok = (
            app.send_customer_receipt(*args)
            if name.startswith("customer")
            else app.send_deposit_email(*args)
        )
        if not ok:
            print(f"{name}: send returned False")
            continue
        save(name, Captured.last)

    print(f"\nPreview files in {OUT}")


if __name__ == "__main__":
    main()
