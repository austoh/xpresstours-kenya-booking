"""Proof that the quote engine reproduces the spec's worked example (§4.5).

    # once, against a fresh database
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/schema.sql
    psql -v ON_ERROR_STOP=1 -d magical_kenya -f db/seed_demo_pricing.sql

    # then
    pip install "psycopg[binary]"
    DATABASE_URL=postgresql://localhost/magical_kenya python tests/test_pricing.py

The expected total is KES 132,660 for 2 resident adults + 1 child (age 9) on the
Maasai Mara 3D/2N road package, 14–16 July 2026.

Runs under pytest as well: `pytest tests/test_pricing.py -q`.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pricing  # noqa: E402

try:
    import psycopg
except ImportError:  # pragma: no cover
    sys.exit('psycopg is required to run this proof:  pip install "psycopg[binary]"')

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres@/magical_kenya?host=/tmp/pgmk"
)

VARIANT = "MARA-3D2N-ROAD-4X4"


def _quote(**overrides):
    params = dict(
        variant_code=VARIANT,
        check_in=date(2026, 7, 14),
        check_out=date(2026, 7, 16),
        residency_tier="RESIDENT",
        adults=2,
        children_ages=[9],
    )
    params.update(overrides)
    with psycopg.connect(DATABASE_URL) as conn:
        return pricing.build_quote(conn, **params)


# The itemisation in §4.5, line for line. Amounts are minor units.
EXPECTED_LINES = [
    ("ACCOMMODATION", "Lodge — full board — adult",              4, 1_700_000, 6_800_000),
    ("ACCOMMODATION", "Lodge — full board — child",              2, 1_020_000, 2_040_000),
    ("TRANSPORT",     "4x4 Land Cruiser with driver-guide",      2, 1_200_000, 2_400_000),
    ("PARK_FEE",      "Maasai Mara entry — adult",               4,   200_000,   800_000),
    ("PARK_FEE",      "Maasai Mara entry — child",               2,   120_000,   240_000),
    ("GUIDE",         "Professional driver-guide",               1,   600_000,   600_000),
    ("SERVICE_FEE",   "Booking service fee (3%)",                1,   386_000,   386_000),
]


def test_worked_example_reproduces_to_the_shilling():
    quote = _quote()

    assert quote["currency"] == "KES"
    assert quote["stay"] == {"check_in": "2026-07-14", "check_out": "2026-07-16", "nights": 2}
    assert quote["party"] == {"adults": 2, "children": 1, "infants": 0}

    actual = [
        (
            line["type"],
            line["label"],
            line["quantity"],
            line["unit"]["amount"],
            line["amount"]["amount"],
        )
        for line in quote["lines"]
    ]
    assert actual == EXPECTED_LINES, actual

    totals = quote["totals"]
    # The 3% fee is charged on 128,800, before the fee itself is added.
    pre_fee = sum(
        line["amount"]["amount"] for line in quote["lines"] if line["type"] != "SERVICE_FEE"
    )
    assert pre_fee == 12_880_000                               # KES 128,800
    assert totals["subtotal"]["amount"] == 13_266_000          # every line, incl. the fee
    assert totals["discount"]["amount"] == 0
    assert totals["total"]["amount"] == 13_266_000             # KES 132,660  <-- the headline
    assert totals["deposit"]["amount"] == 3_980_000            # KES  39,800  (30%, rounded up to 10)
    assert totals["balance"]["amount"] == 9_286_000            # KES  92,860
    assert totals["balance_due_at"] == "2026-06-14"            # 30 days before travel

    # Both nights resolved to the Great Migration peak, from the safari calendar.
    assert [s["type"] for s in quote["seasons"]] == ["PEAK", "PEAK"]
    assert [s["calendar"] for s in quote["seasons"]] == ["safari-2026", "safari-2026"]

    # Park fees are traced back to the tariff rows, so a KWS change is auditable.
    park_lines = [line for line in quote["lines"] if line["type"] == "PARK_FEE"]
    assert all(line["settlement"] == "INCLUDED" for line in park_lines)

    # The snapshot is what a persisted quote row would store.
    assert quote["snapshot"]["rate_plan_id"]
    assert quote["snapshot"]["nights"] == {"2026-07-14": "SAF-PEAK-MIG", "2026-07-15": "SAF-PEAK-MIG"}


def test_low_season_is_cheaper_for_the_same_party():
    quote = _quote(check_in=date(2026, 4, 14), check_out=date(2026, 4, 16))
    assert [s["type"] for s in quote["seasons"]] == ["LOW", "LOW"]
    # 3,920,000 + 1,176,000 + 1,800,000 + 1,040,000 + 600,000 + 256,000
    assert quote["totals"]["total"]["amount"] == 8_792_000   # KES 87,920
    assert quote["totals"]["total"]["amount"] < _quote()["totals"]["total"]["amount"]


def test_unpublished_year_fails_loudly_instead_of_guessing():
    try:
        _quote(check_in=date(2027, 2, 10), check_out=date(2027, 2, 12))
    except pricing.PricingError as exc:
        assert exc.code in ("PRICING_GAP", "NO_RATE_PLAN")
        assert "2027" in exc.message or exc.code == "NO_RATE_PLAN"
    else:  # pragma: no cover
        raise AssertionError("a 2027 quote should not succeed without a 2027 calendar")


# ----------------------------------------------------------------- promo codes
# A fixed clock keeps the promo window assertions deterministic.
PROMO_AT = datetime(2026, 7, 1, tzinfo=timezone.utc)


def _promo_quote(code, **overrides):
    overrides.setdefault("at", PROMO_AT)
    return _quote(promo_code=code, **overrides)


def _promo_error(code, expected_code, **overrides):
    overrides.setdefault("at", PROMO_AT)
    try:
        _quote(promo_code=code, **overrides)
    except pricing.PricingError as exc:
        assert exc.code == expected_code, (code, exc.code, exc.message)
        return exc
    raise AssertionError(f"{code} should have been rejected with {expected_code}")


def test_percent_promo_becomes_a_negative_line():
    plain = _quote()
    quote = _promo_quote("  july10 ")       # codes are case/whitespace insensitive

    subtotal = plain["totals"]["total"]["amount"]          # 13,266,000
    discount = 1_326_600                                    # 10% of the subtotal
    assert quote["totals"]["subtotal"]["amount"] == subtotal
    assert quote["totals"]["discount"]["amount"] == discount
    assert quote["totals"]["total"]["amount"] == 11_939_400
    assert quote["totals"]["deposit"]["amount"] == 3_582_000   # 30%, rounded up to 10
    assert quote["totals"]["balance"]["amount"] == 8_357_400

    last = quote["lines"][-1]
    assert last["type"] == "DISCOUNT"
    assert last["label"] == "Promo JULY10 (−10% off)"
    assert last["quantity"] == 1
    assert last["unit"]["amount"] == -discount
    assert last["amount"]["amount"] == -discount

    # The §4.4 rule 5 invariant: every line, discount included, sums to the total.
    assert sum(line["amount"]["amount"] for line in quote["lines"]) == 13_266_000 - discount

    assert quote["promo"] == {
        "code": "JULY10",
        "description": "10% off Maasai Mara safaris",
        "discount_type": "PERCENT",
        "discount": {"amount": discount, "currency": "KES"},
    }
    assert quote["snapshot"]["promo"]["code"] == "JULY10"
    assert quote["snapshot"]["promo"]["discount_minor"] == discount
    assert quote["snapshot"]["promo"]["requires_revalidation"] is True


def test_fixed_promo_and_the_percentage_cap():
    fixed = _promo_quote("MARA5K")
    assert fixed["totals"]["discount"]["amount"] == 500_000
    assert fixed["totals"]["total"]["amount"] == 12_766_000
    assert fixed["lines"][-1]["label"] == "Promo MARA5K (−5,000 KES off)"

    capped = _promo_quote("CAPPED50")
    # 50% of 13,266,000 would be 6,633,000; the promo caps the giveaway at 1,000,000.
    assert capped["totals"]["discount"]["amount"] == 1_000_000
    assert capped["totals"]["total"]["amount"] == 12_266_000


def test_promo_rejections_are_explicit():
    _promo_error("NOSUCH", "PROMO_NOT_FOUND")
    _promo_error("OLD2025", "PROMO_EXPIRED")
    _promo_error("GONECODE", "PROMO_EXHAUSTED")
    _promo_error("BIGSPEND", "PROMO_MIN_SPEND")
    _promo_error("AMBOSELI20", "PROMO_NOT_APPLICABLE")
    # The clock matters: JULY10 does not exist yet on New Year's Eve 2025.
    _promo_error("JULY10", "PROMO_NOT_YET_VALID",
                 at=datetime(2025, 12, 31, tzinfo=timezone.utc))


# ---------------------------------------------------------- non-resident (USD)
def test_non_resident_quote_is_priced_in_usd():
    quote = _quote(residency_tier="NON_RESIDENT")

    assert quote["currency"] == "USD"
    assert quote["residency_tier"] == "NON_RESIDENT"

    actual = [
        (line["type"], line["label"], line["quantity"],
         line["unit"]["amount"], line["amount"]["amount"])
        for line in quote["lines"]
    ]
    assert actual == [
        ("ACCOMMODATION", "Lodge — full board — adult",            4, 21_000, 84_000),
        ("ACCOMMODATION", "Lodge — full board — child",            2, 12_600, 25_200),
        ("TRANSPORT",     "4x4 Land Cruiser with driver-guide",    2, 15_000, 30_000),
        ("PARK_FEE",      "Maasai Mara entry — adult",             4, 20_000, 80_000),
        ("PARK_FEE",      "Maasai Mara entry — child",             2, 10_000, 20_000),
        ("GUIDE",         "Professional driver-guide",             1,  6_000,  6_000),
        ("SERVICE_FEE",   "Booking service fee (3%)",              1,  7_400,  7_400),
    ], actual
    assert all(line["unit"]["currency"] == "USD" for line in quote["lines"])

    totals = quote["totals"]
    assert totals["subtotal"]["amount"] == 252_600      # $2,526.00
    assert totals["total"]["amount"] == 252_600
    assert totals["deposit"]["amount"] == 75_800        # $758, rounded up to the dollar
    assert totals["balance"]["amount"] == 176_800       # $1,768
    assert totals["discount"]["amount"] == 0

    # The non-resident park tariff is used, not the resident one converted.
    park_lines = [line for line in quote["lines"] if line["type"] == "PARK_FEE"]
    assert [line["unit"]["amount"] for line in park_lines] == [20_000, 10_000]


def test_currency_is_never_converted():
    kes = _quote()
    usd = _quote(residency_tier="NON_RESIDENT")

    assert kes["currency"] == "KES"
    assert usd["currency"] == "USD"
    # The resident quote is unchanged by the USD plan existing.
    assert kes["totals"]["total"]["amount"] == 13_266_000

    try:
        _quote(residency_tier="NON_RESIDENT", currency="KES")
    except pricing.PricingError as exc:
        assert exc.code == "CURRENCY_MISMATCH"
        assert exc.detail["available_currencies"] == ["USD"]
    else:  # pragma: no cover
        raise AssertionError("asking for KES on a USD-only tier must not convert")


if __name__ == "__main__":
    test_worked_example_reproduces_to_the_shilling()
    test_low_season_is_cheaper_for_the_same_party()
    test_unpublished_year_fails_loudly_instead_of_guessing()
    test_percent_promo_becomes_a_negative_line()
    test_fixed_promo_and_the_percentage_cap()
    test_promo_rejections_are_explicit()
    test_non_resident_quote_is_priced_in_usd()
    test_currency_is_never_converted()

    quote = _quote()
    promo_quote = _promo_quote("JULY10")
    usd_quote = _quote(residency_tier="NON_RESIDENT")
    print(pricing.format_quote(usd_quote))
    print()
    print(pricing.format_quote(promo_quote))
    print()
    print("Checks passed:")
    print("  itemisation matches §4.5 line for line")
    print("  total     KES", f"{quote['totals']['total']['amount'] / 100:,.0f}")
    print("  deposit   KES", f"{quote['totals']['deposit']['amount'] / 100:,.0f}")
    print("  balance   KES", f"{quote['totals']['balance']['amount'] / 100:,.0f}",
          "(due", quote["totals"]["balance_due_at"] + ")")
    print("  April (LOW season) total: KES 87,920")
    print("  a 2027 date raises PricingError instead of inventing a rate")
    print("  JULY10 removes KES 13,266 as its own negative line; total KES",
          f"{promo_quote['totals']['total']['amount'] / 100:,.0f}")
    print("  exhausted / expired / wrong-scope / min-spend codes each raise PricingError")
    print("  non-resident quote in USD: total $",
          f"{usd_quote['totals']['total']['amount'] / 100:,.2f}",
          "· deposit $", f"{usd_quote['totals']['deposit']['amount'] / 100:,.2f}")
    print("  KES requested for a USD-only tier raises CURRENCY_MISMATCH")
