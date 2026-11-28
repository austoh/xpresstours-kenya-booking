"""The team signs in once with the access key, instead of carrying it in every URL.

    # against a database with the schema loaded
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_admin_login.py

The key comes from ADMIN_KEY (set below before the app is imported), which is
the same setting the site reads from .env in production.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["ADMIN_KEY"] = "login-test-key"

import app as site  # noqa: E402

KEY = os.environ["ADMIN_KEY"]


def _client():
    return site.app.test_client()


def test_visiting_the_admin_pages_asks_you_to_sign_in():
    client = _client()
    for path in ("/admin", "/admin/reconciliation"):
        page = client.get(path)
        assert page.status_code == 303, path
        assert "/admin/login" in page.headers["Location"]

    login = client.get("/admin/login")
    assert login.status_code == 200
    assert "Access key" in login.get_data(as_text=True)


def test_the_wrong_key_is_refused():
    client = _client()
    page = client.post("/admin/login", data={"key": "not-the-key"})
    assert page.status_code == 401
    assert "not right" in page.get_data(as_text=True)

    # Still signed out, so the bookings page bounces back to the form.
    assert client.get("/admin").status_code == 303


def test_the_right_key_signs_you_in_and_opens_the_bookings():
    client = _client()
    page = client.post("/admin/login", data={"key": KEY, "next": "/admin"})
    assert page.status_code == 303
    assert page.headers["Location"].endswith("/admin")

    admin = client.get("/admin")
    assert admin.status_code == 200
    assert "Booking requests" in admin.get_data(as_text=True)

    # A signed-in browser is not shown the form again.
    assert client.get("/admin/login").status_code == 303


def test_a_key_link_still_works_and_signs_the_browser_in():
    client = _client()
    page = client.get(f"/admin?key={KEY}")
    assert page.status_code == 200

    # The key was only in the first address; the session carries it now.
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/reconciliation").status_code == 200


def test_signing_out_ends_the_session():
    client = _client()
    client.post("/admin/login", data={"key": KEY})

    page = client.post("/admin/logout")
    assert page.status_code == 303
    assert client.get("/admin").status_code == 303


def test_the_login_cannot_bounce_you_to_another_site():
    client = _client()
    page = client.post(
        "/admin/login", data={"key": KEY, "next": "https://evil.example/steal"}
    )
    assert page.status_code == 303
    assert "evil.example" not in page.headers["Location"]
    assert page.headers["Location"].endswith("/admin")


if __name__ == "__main__":
    test_visiting_the_admin_pages_asks_you_to_sign_in()
    print("  ✓ /admin and the money queue send a signed-out visitor to the form")
    test_the_wrong_key_is_refused()
    print("  ✓ a wrong key is refused and leaves you signed out")
    test_the_right_key_signs_you_in_and_opens_the_bookings()
    print("  ✓ the right key opens the bookings and the form stops showing")
    test_a_key_link_still_works_and_signs_the_browser_in()
    print("  ✓ an old ?key= link still works and signs the browser in")
    test_signing_out_ends_the_session()
    print("  ✓ signing out ends the session")
    test_the_login_cannot_bounce_you_to_another_site()
    print("  ✓ the redirect target cannot leave this site")
    print("Checks passed.")
