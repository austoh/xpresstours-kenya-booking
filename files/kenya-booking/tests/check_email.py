"""Send a test email using the same settings the booking alerts use.

    python tests/check_email.py

Tells you plainly whether the site can send mail, and what to fix if it can't.
"""

import os
import smtplib
import ssl
import sys
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402  (loads .env and exposes the mail helpers)


def explain(exc):
    text = str(exc)
    if "535" in text or "Username and Password not accepted" in text:
        return (
            "Gmail rejected the login. SMTP_PASSWORD must be the 16-character App "
            "Password, not your normal Gmail password, and SMTP_USER must be the "
            "full Gmail address. Delete the old app password and make a new one if "
            "you're unsure."
        )
    if "534" in text or "Application-specific password required" in text:
        return (
            "Gmail wants an App Password. Turn on 2-Step Verification first, then "
            "create an app password at myaccount.google.com/apppasswords."
        )
    if "Connection refused" in text or "timed out" in text or "Network is unreachable" in text:
        return (
            "Couldn't reach the mail server. Check SMTP_HOST=smtp.gmail.com and "
            "SMTP_PORT=587, and that the machine has internet access."
        )
    if "Sender address rejected" in text or "550" in text:
        return (
            "Gmail refused the From address. Set SMTP_FROM to the same Gmail "
            "address as SMTP_USER."
        )
    return "Raw error above. Double-check every line of the Gmail section in .env."


def main():
    recipients = app.notify_recipients()
    settings = app.smtp_settings()

    print("Settings from .env")
    print(f"  recipients : {recipients or '(none — NOTIFY_EMAIL is empty)'}")
    print(f"  sending as : {settings['sender']}")
    print(f"  server     : {settings['host']}:{settings['port']} ({settings['tls']})")
    print(f"  username   : {settings['user'] or '(none)'}")

    if not recipients:
        print("\nNothing to do: set NOTIFY_EMAIL in .env first.")
        return 1
    if not settings["user"] or settings["password"].startswith("PASTE-"):
        print("\nThe app password hasn't been pasted into .env yet.")
        print("Open .env, replace PASTE-THE-16-CHARACTER-APP-PASSWORD-HERE with the")
        print("password Google gave you, save, and run this again.")
        return 1

    message = EmailMessage()
    message["Subject"] = "XpressTours test — booking emails are working"
    message["From"] = settings["sender"]
    message["To"] = ", ".join(recipients)
    message["Date"] = formatdate(localtime=True)
    message.set_content(
        "This is a test from your XpressTours booking site.\n\n"
        "If you're reading it, your Gmail settings are correct and you will "
        "receive a booking alert and a deposit alert the same way.\n\n"
        f"Sent {datetime.now().strftime('%d %b %Y, %H:%M')}\n"
    )

    try:
        if settings["tls"] == "ssl":
            server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=20)
        else:
            server = smtplib.SMTP(settings["host"], settings["port"], timeout=20)
        with server:
            if settings["tls"] == "starttls":
                server.starttls(context=ssl.create_default_context())
            if settings["user"]:
                server.login(settings["user"], settings["password"])
            server.send_message(message)
    except Exception as exc:  # noqa: BLE001
        print(f"\nFAILED: {exc}\n")
        print(explain(exc))
        return 1

    print(f"\nSent. Check {', '.join(recipients)} — the test email should arrive in seconds.")
    print("If it isn't there, look in Spam, then in Gmail's 'All Mail'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
