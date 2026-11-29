"""Who sees what: one account per level and job, then walk the admin pages.

Run from the project folder:

    PYTHONPATH="$PWD" .venv/bin/python tests/check_privileges.py

Makes four throwaway accounts, signs each one in, and checks that the money
pages and the sign-in report are open to exactly the people they should be,
and that the booking list leaves the money columns out for everybody else.
The accounts are deleted again at the end.
"""

from __future__ import annotations

import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import env_file  # noqa: E402

env_file.load()

import app as site  # noqa: E402
import team  # noqa: E402

PASSWORD = "check-" + secrets.token_urlsafe(12)

# (level, job, may see money, may see the activity report, may manage accounts,
#  may see the guest's email address)
CASES = [
    ("staff", "office", False, False, False, True),
    ("staff", "accounts", True, False, False, True),
    ("manager", "operations", True, False, False, True),
    ("owner", "office", True, True, True, True),
    ("staff", "driver", False, False, False, False),
    ("staff", "guide", False, False, False, False),
    ("staff", "airport", False, False, False, False),
]

failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"  {'ok' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def main() -> int:
    with site.app.app_context():
        client = site.app.test_client()
        emails = {}
        row = site.get_db().execute(
            "SELECT contact_email::text AS address FROM booking "
            " ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        guest_address = row["address"] if row else "no-guest-on-file"
        try:
            for level, job, *_ in CASES:
                email = f"check-{level}-{job}-{secrets.token_hex(4)}@example.test"
                team.create(
                    site.get_db(),
                    email=email,
                    full_name=f"Check {level} {job}",
                    password=PASSWORD,
                    level=level,
                    role=job,
                )
                site.get_db().commit()
                emails[(level, job)] = email

            # The owner's own view first, as the yardstick.
            for level, job, money, activity, accounts, guest_email in CASES:
                email = emails[(level, job)]
                print(f"\n{level} / {job}  ({email})")
                client = site.app.test_client()
                signed_in = client.post(
                    "/admin/login",
                    data={"email": email, "password": PASSWORD, "next": "/admin"},
                )
                check(signed_in.status_code == 303, "signs in")

                page = client.get("/admin")
                body = page.get_data(as_text=True)
                check(page.status_code == 200, "booking list opens")
                check(
                    ("<th>Estimate</th>" in body) is money,
                    "money columns shown" if money else "money columns left out",
                )
                check(
                    ("admin/reconciliation" in body) is money,
                    "money-differences link shown" if money else "no money link",
                )
                check(
                    ("admin/activity" in body) is activity,
                    "activity link shown" if activity else "no activity link",
                )
                check(
                    ("admin/team" in body) is accounts,
                    "team-accounts link shown" if accounts else "no team link",
                )
                check("admin/suppliers" in body, "hotel contacts link shown")
                check(
                    (guest_address in body) is guest_email,
                    "guest email shown" if guest_email else "guest email left out",
                )
                check("wa.me" in body, "guest phone still there")

                want = 200 if money else 403
                check(
                    client.get("/admin/reconciliation").status_code == want,
                    f"money differences page {want}",
                )
                want = 200 if activity else 403
                check(
                    client.get("/admin/activity").status_code == want,
                    f"activity report {want}",
                )
                want = 200 if accounts else 403
                check(
                    client.get("/admin/team").status_code == want,
                    f"team accounts {want}",
                )
                check(client.get("/admin/suppliers").status_code == 200, "hotel contacts open")

            # The driver's briefing is a separate message, so check it too.
            print("\ndriver briefing")
            booking = site.site_bookings.find(site.get_db(), "SSK-261126-CTSY")
            sheet = {
                "departure_time": "07:30",
                "meet_point": "Lobby, Sarova Panafric, Nairobi",
                "program": "Nairobi to Maasai Mara via Narok.",
            }
            subject, text, sections = site.briefings.driver_briefing(
                booking, "Demo Driver", sheet
            )
            check(booking["email"] not in text, "guest email is not in the driver briefing")
            check(booking["phone"] in text, "guest phone is in the driver briefing")

            # The main admin key never lost anything.
            print("\nmain admin key")
            key_client = site.app.test_client()
            keyed = key_client.get("/admin", query_string={"key": os.environ["ADMIN_KEY"]})
            check(keyed.status_code == 200, "booking list opens")
            keyed_body = keyed.get_data(as_text=True)
            check("<th>Estimate</th>" in keyed_body, "money columns shown")
            check(guest_address in keyed_body, "guest email shown")
            check(key_client.get("/admin/reconciliation").status_code == 200, "money differences 200")
            check(key_client.get("/admin/activity").status_code == 200, "activity report 200")
            check(key_client.get("/admin/team").status_code == 200, "team accounts 200")
        finally:
            db = site.get_db()
            for email in emails.values():
                db.execute("DELETE FROM team_user WHERE email = %s", (email,))
            db.commit()
            print("\ncleanup: throwaway accounts removed")

    print("")
    if failures:
        print(f"FAIL: {len(failures)} check(s) did not hold")
        for line in failures:
            print("  -", line)
        return 1
    print("PASS: privileges match the job description")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
