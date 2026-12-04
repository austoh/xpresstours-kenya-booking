"""Photos posted from the team screen — files on disk, rows in ``media_asset``.

Every trip page already has a gallery: the built-in photographs in
``static/img/``. This module lets the team add to it without touching code. An
upload is checked (a real JPEG, PNG or WebP under 8 MB), written to
``static/uploads/`` under a generated name, and recorded in the spec's
``media_asset`` table with the package it belongs to and the caption shown under
it. One of a trip's posted photos can be marked as its main image (``is_hero``),
which puts it at the top of the trip page instead of the built-in photograph.

Two columns are the site's own, added by ``site_db.ensure_schema``:
``package_slug`` (which trip's gallery it joins) and ``sort_order``. Everything
else — storage key, mime type, byte size, alt text, caption, ``created_at`` and
the soft-delete ``deleted_at`` — is the spec's.

Deleting a photo is a soft delete: the row keeps its history, ``deleted_at``
hides it from the public page, and the file is removed to free the disk.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from datetime import datetime, timezone

UPLOAD_SUBDIR = "uploads"
MAX_BYTES = 8 * 1024 * 1024

# Extension -> canonical extension and MIME type. The bytes decide the type; the
# extension is only a hint that gets replaced by what the file really is.
ALLOWED = {
    ".jpg": (".jpg", "image/jpeg"),
    ".jpeg": (".jpg", "image/jpeg"),
    ".png": (".png", "image/png"),
    ".webp": (".webp", "image/webp"),
}

UPLOAD_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "static", UPLOAD_SUBDIR
)

_INSERT = """
INSERT INTO media_asset (
    storage_key, mime_type, alt_text, caption, byte_size, package_slug, sort_order
) VALUES (%s, %s, %s, %s, %s, %s, %s)
RETURNING id::text AS id, storage_key, caption, alt_text
"""

_RECENT = """
SELECT id::text AS id,
       storage_key,
       mime_type,
       alt_text,
       caption,
       byte_size,
       package_slug,
       is_hero,
       to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI') AS created_at
  FROM media_asset
 WHERE deleted_at IS NULL
 ORDER BY created_at DESC, sort_order
 LIMIT %s
"""

_PUBLIC = """
SELECT storage_key, alt_text, caption, is_hero
  FROM media_asset
 WHERE deleted_at IS NULL
   AND package_slug = %s
   AND mime_type LIKE 'image/%%'
 ORDER BY sort_order, created_at
"""


class PhotoError(ValueError):
    """The upload cannot be accepted, with a message the team can act on."""


def sniff_mime(head: bytes) -> str | None:
    """The image type from its first bytes, or None if it is not one we post."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def store(upload) -> dict:
    """Check one uploaded image and write it to the uploads folder.

    Raises ``PhotoError`` before writing anything if the file is missing, too
    big, or not one of the three image types. Returns the storage key, the MIME
    type and the size; the caller records the row. Shared with the hotel portal,
    so a hotel's photos are checked exactly like the team's.
    """
    if upload is None or not (upload.filename or "").strip():
        raise PhotoError("Choose an image to upload.")

    extension = os.path.splitext(upload.filename)[1].lower()
    if extension not in ALLOWED:
        raise PhotoError("Photos must be JPEG, PNG or WebP files.")

    data = upload.read()
    if not data:
        raise PhotoError("That file is empty.")
    if len(data) > MAX_BYTES:
        raise PhotoError(
            f"That photo is {len(data) / 1024 / 1024:.1f} MB — the limit is 8 MB. "
            "Resize it and try again."
        )

    mime = sniff_mime(data[:12])
    if mime is None:
        raise PhotoError("That file is not a JPEG, PNG or WebP image.")

    extension = ALLOWED[extension][0] if ALLOWED[extension][1] == mime else {
        "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    }[mime]
    name = f"{uuid.uuid4().hex}{extension}"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    path = os.path.join(UPLOAD_DIR, name)
    with open(path, "wb") as handle:
        handle.write(data)

    return {
        "storage_key": f"{UPLOAD_SUBDIR}/{name}",
        "path": path,
        "mime_type": mime,
        "byte_size": len(data),
    }


def discard(stored: dict | None) -> None:
    """Remove a file written by ``store`` when its row could not be saved."""
    path = (stored or {}).get("path")
    if not path:
        return
    try:
        os.remove(path)
    except OSError:  # pragma: no cover - the file is already gone
        pass


def save(conn, upload, *, package_slug: str, caption: str = "", alt_text: str = "") -> dict:
    """Store one uploaded photo and record it. Returns the new row.

    Raises ``PhotoError`` before writing anything if the file is missing, too
    big, or not one of the three image types. The file is written first; if the
    database insert then fails the caller's rollback leaves the file orphaned,
    so it is removed here on the way out.
    """
    stored = store(upload)

    caption = (caption or "").strip()
    alt_text = (alt_text or "").strip() or caption or "Photo from XpressTours"

    try:
        row = conn.execute(
            _INSERT,
            (
                stored["storage_key"],
                stored["mime_type"],
                alt_text,
                caption or None,
                stored["byte_size"],
                package_slug,
                _next_sort_order(conn, package_slug),
            ),
        ).fetchone()
    except Exception:
        discard(stored)
        raise

    return row


def _next_sort_order(conn, package_slug: str) -> int:
    """New photos go after the ones already posted for that trip."""
    row = conn.execute(
        "SELECT COALESCE(max(sort_order), 0) + 1 AS next "
        "FROM media_asset WHERE package_slug = %s AND deleted_at IS NULL",
        (package_slug,),
    ).fetchone()
    return int(row["next"])


def for_package(conn, package_slug: str) -> list[dict]:
    """The photos posted for one trip, oldest first, for its public gallery."""
    return conn.execute(_PUBLIC, (package_slug,)).fetchall()


def set_hero(conn, photo_id: str) -> dict | None:
    """Make one posted photo its trip's main image.

    Any photo previously chosen for that trip steps down, so a trip has one main
    photo at a time. Returns the trip it belongs to, or None if the photo is gone.
    """
    row = conn.execute(
        "SELECT package_slug FROM media_asset "
        " WHERE id = %s::uuid AND deleted_at IS NULL",
        (photo_id,),
    ).fetchone()
    if row is None:
        return None

    conn.execute(
        "UPDATE media_asset SET is_hero = false "
        " WHERE package_slug = %s AND is_hero AND deleted_at IS NULL",
        (row["package_slug"],),
    )
    conn.execute(
        "UPDATE media_asset SET is_hero = true WHERE id = %s::uuid", (photo_id,)
    )
    return {"package_slug": row["package_slug"]}


def clear_hero(conn, package_slug: str) -> int:
    """Go back to the trip's built-in photograph."""
    cursor = conn.execute(
        "UPDATE media_asset SET is_hero = false "
        " WHERE package_slug = %s AND is_hero AND deleted_at IS NULL",
        (package_slug,),
    )
    return cursor.rowcount


def recent(conn, limit: int = 60) -> list[dict]:
    """Newest photos first, for the team's screen."""
    return conn.execute(_RECENT, (limit,)).fetchall()


def delete(conn, photo_id: str) -> str | None:
    """Soft-delete a photo and remove its file. Returns the storage key or None."""
    row = conn.execute(
        "UPDATE media_asset SET deleted_at = now() "
        "WHERE id = %s::uuid AND deleted_at IS NULL "
        "RETURNING storage_key",
        (photo_id,),
    ).fetchone()
    if row is None:
        return None

    path = os.path.join(UPLOAD_DIR, os.path.basename(row["storage_key"]))
    try:
        os.remove(path)
    except OSError:  # pragma: no cover - already deleted from disk
        pass
    return row["storage_key"]


# ----------------------------------------------------------------- Outdated
# Three kinds of image go stale: a posted photo the team removed (kept as a
# soft-deleted row), a posted photo nobody has looked at for months and which is
# not a trip's main image, and a built-in photograph that no page, template or
# stylesheet mentions any more. All three are listed on the team's "Outdated
# images" screen, and each one is deleted only when the owner picks it, one photo
# at a time. Nothing here runs on its own.

_REMOVED = """
SELECT id::text AS id,
       storage_key,
       mime_type,
       alt_text,
       caption,
       byte_size,
       package_slug,
       is_hero,
       to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS created_at,
       to_char(deleted_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS removed_at
  FROM media_asset
 WHERE deleted_at IS NOT NULL
 ORDER BY deleted_at DESC
 LIMIT %s
"""

_AGED = """
SELECT id::text AS id,
       storage_key,
       mime_type,
       alt_text,
       caption,
       byte_size,
       package_slug,
       is_hero,
       to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI') AS created_at
  FROM media_asset
 WHERE deleted_at IS NULL
   AND is_hero = false
   AND created_at < now() - make_interval(days => %s)
 ORDER BY created_at
 LIMIT %s
"""

# Folders whose files are not built-in site photographs.
_SKIP_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "backups",
    "db",
    "image-originals",
    "logs",
    "uploads",
    "tests",
}

_TEXT_SUFFIXES = (".py", ".html", ".css", ".js", ".json", ".md", ".txt")
_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
_IMAGE_NAME = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]*\.(?:jpg|jpeg|png|webp|svg)", re.IGNORECASE
)


def removed(conn, limit: int = 100) -> list[dict]:
    """Photos the team took off the site; their rows are still here."""
    return conn.execute(_REMOVED, (limit,)).fetchall()


def aged(conn, days: int = 90, limit: int = 100) -> list[dict]:
    """Posted photos older than ``days`` that are not a trip's main image."""
    return conn.execute(_AGED, (int(days), limit)).fetchall()


def purge_removed(conn, photo_id: str) -> str | None:
    """Forget a removed photo for good: its row, and any file left on disk."""
    row = conn.execute(
        "DELETE FROM media_asset "
        " WHERE id = %s::uuid AND deleted_at IS NOT NULL "
        "RETURNING storage_key",
        ((photo_id or "").strip(),),
    ).fetchone()
    if row is None:
        return None
    _remove_upload(row["storage_key"])
    return row["storage_key"]


def _remove_upload(storage_key: str) -> None:
    path = os.path.join(UPLOAD_DIR, os.path.basename(storage_key or ""))
    try:
        os.remove(path)
    except OSError:  # pragma: no cover - already gone
        pass


def referenced_names(root: str) -> set[str]:
    """Every image file name mentioned anywhere in the site's source.

    Templates render galleries from ``data.py``, so a photograph that is still
    in use always has its file name written down in a Python file, a template or
    a stylesheet. Names are compared case-insensitively.
    """
    names: set[str] = set()
    for base, dirs, files in os.walk(root):
        dirs[:] = [
            folder
            for folder in dirs
            if folder not in _SKIP_DIRS and not folder.startswith(".")
        ]
        for name in files:
            if not name.lower().endswith(_TEXT_SUFFIXES):
                continue
            path = os.path.join(base, name)
            try:
                if os.path.getsize(path) > 2_000_000:
                    continue
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    text = handle.read()
            except OSError:  # pragma: no cover - unreadable file
                continue
            names.update(match.group(0).lower() for match in _IMAGE_NAME.finditer(text))
    return names


def unused_builtin(root: str, min_age_days: int = 7) -> list[dict]:
    """Built-in photos no page mentions, and that are not brand new.

    The age guard keeps a photograph that was just added to ``static/img`` from
    being listed before the edit that uses it lands.
    """
    referenced = referenced_names(root)
    cutoff = time.time() - min_age_days * 86_400
    found: list[dict] = []
    for sub in ("img", os.path.join("img", "sm"), os.path.join("img", "md")):
        folder = os.path.join(root, "static", sub)
        if not os.path.isdir(folder):  # pragma: no cover - layout is fixed
            continue
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith(_IMAGE_SUFFIXES):
                continue
            path = os.path.join(folder, name)
            if not os.path.isfile(path) or name.lower() in referenced:
                continue
            stat = os.stat(path)
            if stat.st_mtime > cutoff:
                continue
            found.append(
                {
                    "name": name,
                    "rel": os.path.relpath(path, root).replace(os.sep, "/"),
                    "bytes": stat.st_size,
                    "modified": datetime.fromtimestamp(
                        stat.st_mtime, timezone.utc
                    ).strftime("%Y-%m-%d"),
                }
            )
    found.sort(key=lambda item: item["rel"])
    return found


def delete_builtin(root: str, rel: str) -> str:
    """Delete one unused built-in photograph from disk.

    Only files under ``static/img/`` that the source no longer mentions can be
    deleted, so a mistaken form post cannot remove a photograph that is in use
    or reach outside the site's folder.
    """
    rel = (rel or "").strip().replace("\\", "/")
    if not rel.startswith("static/img/") or ".." in rel.split("/"):
        raise PhotoError("That file is not a built-in photograph.")
    if rel.rsplit("/", 1)[-1].lower() in referenced_names(root):
        raise PhotoError("That photograph is still used on a page.")
    path = os.path.join(root, *rel.split("/"))
    if not os.path.isfile(path):
        raise PhotoError("That file is already gone.")
    os.remove(path)
    return rel
