"""Print an itemised quote for one trip, straight from the catalog.

This is the quickest way to see whether a price migration did what you meant:
it builds a real quote through ``pricing.build_quote`` — the same code the
booking form uses — and prints the itemisation line by line.

    ./.venv/bin/python tests/check_quote.py --variant MARA-3D2N-ROAD-4X4 --check-in 2027-04-13
    ./.venv/bin/python tests/check_quote.py --variant MARA-BUDGET-3D2N --check-in 2027-04-13
    ./.venv/bin/python tests/check_quote.py --variant MARA-3D2N-ROAD-4X4 \
        --check-in 2027-04-13 --residency NON_RESIDENT

``DATABASE_URL`` is read from the environment, and from ``.env`` when it is not
exported, through ``env_file`` — the same loader the cron jobs use.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import env_file  # noqa: E402
import pricing    # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Print an itemised quote.")
    parser.add_argument("--variant", required=True, help="variant code, e.g. MARA-3D2N-ROAD-4X4")
    parser.add_argument("--check-in", required=True, help="YYYY-MM-DD")
    parser.add_argument("--nights", type=int, default=2, help="nights (default 2)")
    parser.add_argument("--adults", type=int, default=2, help="adults (default 2)")
    parser.add_argument("--children", default="", help="child ages, comma separated: 8,11")
    parser.add_argument(
        "--residency",
        default="RESIDENT",
        choices=("RESIDENT", "NON_RESIDENT"),
        help="residency tier (default RESIDENT, priced in KES)",
    )
    parser.add_argument("--currency", default=None, help="optional currency guard, KES or USD")
    args = parser.parse_args()

    dsn = env_file.database_url()
    if not dsn:
        print("DATABASE_URL is not set — looked in .env and the environment.", file=sys.stderr)
        return 2

    try:
        check_in = date.fromisoformat(args.check_in)
    except ValueError:
        print(f"--check-in {args.check_in!r} is not a YYYY-MM-DD date.", file=sys.stderr)
        return 2

    try:
        ages = [int(age) for age in args.children.split(",") if age.strip()]
    except ValueError:
        print("--children takes ages as numbers, e.g. 8,11", file=sys.stderr)
        return 2

    try:
        import psycopg
    except ImportError:
        print("psycopg is not installed: ./.venv/bin/pip install -r requirements.txt", file=sys.stderr)
        return 2

    check_out = None if args.nights <= 0 else check_in + timedelta(days=args.nights)

    with psycopg.connect(dsn) as conn:
        try:
            quote = pricing.build_quote(
                conn,
                variant_code=args.variant,
                check_in=check_in,
                check_out=check_out,
                residency_tier=args.residency,
                adults=args.adults,
                children_ages=ages,
                currency=args.currency,
            )
        except pricing.PricingError as exc:
            print(f"{exc.code}: {exc.message}", file=sys.stderr)
            return 1

    print(pricing.format_quote(quote))

    # Only meaningful with adults alone: a child is quoted at the child rate,
    # so dividing by heads would not be the price of any one of them.
    if args.adults and not ages:
        each = quote["totals"]["total"]["amount"] / 100 / args.adults
        print(f"\nper adult: {each:,.2f} {quote['currency']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
