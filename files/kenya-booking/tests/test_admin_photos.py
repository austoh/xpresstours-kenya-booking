"""The team can post photos to a trip's gallery — and only real images (§ site photos).

    # against a database with the schema loaded
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_admin_photos.py

Uploads are real multipart requests through the signed-in admin session. The
test writes into static/uploads/ and removes everything it created afterwards.
"""

from __future__ import annotations

import base64
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["ADMIN_KEY"] = "photo-test-key"

import psycopg  # noqa: E402

import app as site  # noqa: E402
import photos as photo_store  # noqa: E402

DSN = os.environ["DATABASE_URL"]
KEY = os.environ["ADMIN_KEY"]
SLUG = "maasai-mara"
MARKER = "Photo test"

# A 1x1 transparent PNG — small, real, and recognisable by its first bytes.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
    "hKmMIQAAAABJRU5ErkJggg=="
)


def _client(signed_in=True):
    client = site.app.test_client()
    if signed_in:
        client.post("/admin/login", data={"key": KEY})
    return client


def _upload(client, *, filename="test.png", data=PNG, caption=f"{MARKER} one", **form):
    payload = {"package_slug": SLUG, "caption": caption, "alt_text": "", **form}
    payload["image"] = (io.BytesIO(data), filename)
    return client.post(
        "/admin/photos", data=payload, content_type="multipart/form-data"
    )


def _rows():
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            "SELECT id::text, storage_key, mime_type, alt_text, caption, "
            "       package_slug, deleted_at "
            "  FROM media_asset WHERE caption LIKE %s ORDER BY created_at",
            (f"{MARKER}%",),
        ).fetchall()


def _clear():
    with psycopg.connect(DSN) as conn:
        keys = [
            row[0]
            for row in conn.execute(
                "SELECT storage_key FROM media_asset WHERE caption LIKE %s",
                (f"{MARKER}%",),
            ).fetchall()
        ]
        conn.execute(
            "DELETE FROM media_asset WHERE caption LIKE %s", (f"{MARKER}%",)
        )
    for key in keys:
        try:
            os.remove(os.path.join(photo_store.UPLOAD_DIR, os.path.basename(key)))
        except OSError:
            pass


def test_posting_a_photo_puts_it_in_the_trip_gallery():
    client = _client()
    response = _upload(client)
    assert response.status_code == 303, response.get_data(as_text=True)[:400]

    rows = _rows()
    assert len(rows) == 1
    _id, storage_key, mime, alt, caption, slug, deleted_at = rows[0]
    assert mime == "image/png"
    assert slug == SLUG
    assert caption == f"{MARKER} one"
    assert alt == f"{MARKER} one"          # the caption stands in for the alt text
    assert deleted_at is None
    assert os.path.exists(
        os.path.join(photo_store.UPLOAD_DIR, os.path.basename(storage_key))
    )

    # And the public page shows it in the gallery.
    page = client.get(f"/packages/{SLUG}")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert storage_key in html
    assert f"{MARKER} one" in html


def test_a_file_that_is_not_an_image_is_refused():
    client = _client()
    before = len(_rows())

    response = _upload(client, filename="holiday.jpg", data=b"this is not a photo")
    assert response.status_code == 400
    assert "not a JPEG, PNG or WebP" in response.get_data(as_text=True)
    assert len(_rows()) == before


def test_a_wrong_file_type_is_refused():
    client = _client()
    before = len(_rows())
    response = _upload(client, filename="animation.gif", data=PNG)

    assert response.status_code == 400
    assert "must be JPEG, PNG or WebP" in response.get_data(as_text=True)
    assert len(_rows()) == before


def test_removing_a_photo_takes_it_off_the_site_and_the_disk():
    client = _client()
    _upload(client, caption=f"{MARKER} remove me")
    row = _rows()[-1]
    photo_id, storage_key = row[0], row[1]
    path = os.path.join(photo_store.UPLOAD_DIR, os.path.basename(storage_key))
    assert os.path.exists(path)

    response = client.post("/admin/photos/delete", data={"photo_id": photo_id})
    assert response.status_code == 303

    assert _rows()[-1][6] is not None      # deleted_at set: kept in history
    assert not os.path.exists(path)
    assert storage_key not in client.get(f"/packages/{SLUG}").get_data(as_text=True)


def test_one_photo_can_be_the_trips_main_image():
    client = _client()
    _upload(client, caption=f"{MARKER} hero one")
    first = [row for row in _rows() if row[4] == f"{MARKER} hero one"][-1]
    _upload(client, caption=f"{MARKER} hero two")
    second = [row for row in _rows() if row[4] == f"{MARKER} hero two"][-1]

    # Chosen: it becomes the big image at the top of the trip page…
    response = client.post("/admin/photos/hero", data={"photo_id": first[0]})
    assert response.status_code == 303
    html = client.get(f"/packages/{SLUG}").get_data(as_text=True)
    assert f"--hero:url('/static/{first[1]}?v=" in html
    # …and it is not shown a second time in the gallery below.
    assert html.count(first[1]) == 1

    # Choosing another replaces it: a trip has one main photo at a time.
    assert client.post("/admin/photos/hero", data={"photo_id": second[0]}).status_code == 303
    html = client.get(f"/packages/{SLUG}").get_data(as_text=True)
    assert f"--hero:url('/static/{second[1]}?v=" in html
    assert html.count(second[1]) == 1
    assert html.count(first[1]) == 2      # back in the gallery: button + image
    with psycopg.connect(DSN) as conn:
        heroes = [
            row[0]
            for row in conn.execute(
                "SELECT id::text FROM media_asset "
                " WHERE package_slug = %s AND is_hero AND deleted_at IS NULL",
                (SLUG,),
            ).fetchall()
        ]
    assert heroes == [second[0]]

    # And the built-in photograph can be put back.
    assert client.post("/admin/photos/hero", data={"package_slug": SLUG}).status_code == 303
    html = client.get(f"/packages/{SLUG}").get_data(as_text=True)
    assert f"--hero:url('/static/img/{site.PACKAGE_BY_SLUG[SLUG]['image']}?v=" in html


def test_removing_the_main_photo_brings_the_built_in_back():
    client = _client()
    _upload(client, caption=f"{MARKER} hero to remove")
    row = [r for r in _rows() if r[4] == f"{MARKER} hero to remove"][-1]
    client.post("/admin/photos/hero", data={"photo_id": row[0]})

    assert client.post(
        "/admin/photos/delete", data={"photo_id": row[0]}
    ).status_code == 303
    html = client.get(f"/packages/{SLUG}").get_data(as_text=True)
    assert f"--hero:url('/static/img/{site.PACKAGE_BY_SLUG[SLUG]['image']}?v=" in html


def test_posting_needs_the_team_sign_in():
    client = _client(signed_in=False)
    response = _upload(client, caption=f"{MARKER} unauthorised")

    assert response.status_code == 303
    assert "/admin/login" in response.headers["Location"]
    with psycopg.connect(DSN) as conn:
        created = conn.execute(
            "SELECT count(*) FROM media_asset WHERE caption = %s",
            (f"{MARKER} unauthorised",),
        ).fetchone()[0]
    assert created == 0

    choose = client.post(
        "/admin/photos/hero", data={"photo_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert choose.status_code == 303
    assert "/admin/login" in choose.headers["Location"]


if __name__ == "__main__":
    _clear()
    try:
        test_posting_a_photo_puts_it_in_the_trip_gallery()
        print("  ✓ a posted photo is stored, recorded and shown on the trip page")
        test_a_file_that_is_not_an_image_is_refused()
        print("  ✓ a file that isn't an image is refused")
        test_a_wrong_file_type_is_refused()
        print("  ✓ a .gif is refused before anything is written")
        test_removing_a_photo_takes_it_off_the_site_and_the_disk()
        print("  ✓ removing a photo soft-deletes it, deletes the file, leaves the page")
        test_one_photo_can_be_the_trips_main_image()
        print("  ✓ a chosen photo becomes the trip's main image, one at a time")
        test_removing_the_main_photo_brings_the_built_in_back()
        print("  ✓ removing the main photo brings the built-in photograph back")
        test_posting_needs_the_team_sign_in()
        print("  ✓ posting requires the team sign-in")
    finally:
        _clear()
    print("Checks passed.")
