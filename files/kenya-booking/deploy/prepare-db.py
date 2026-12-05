"""Get a brand-new database ready for the site, then bring an older one up to date.

A hosted preview starts with an empty PostgreSQL database. The site refuses to
open the booking pages until the tables exist, and ``db/schema.sql`` is a
create-everything script that cannot be run twice, so the load happens once,
guarded by "is the booking table already there?". ``site_db.ensure_schema()``
then adds the tables and columns the site has grown since, which is safe to run
on every start.

    python deploy/prepare-db.py

Run by the hosted preview's start command, before gunicorn.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import site_db  # noqa: E402 - needs ROOT on the path first


def main() -> int:
    try:
        db = site_db.connect()
    except site_db.StoreUnavailable as exc:
        print(f"No database to prepare: {exc}", file=sys.stderr)
        return 1
    try:
        loaded = db.execute(
            "SELECT to_regclass('public.booking') AS name"
        ).fetchone()["name"]
        if loaded is None:
            sql = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
            db.conn.execute(sql)
            db.commit()
            print("Loaded db/schema.sql into the empty database.")
        else:
            print("Schema already loaded; leaving the data alone.")
    finally:
        db.close()

    site_db.ensure_schema()
    print("Database ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
