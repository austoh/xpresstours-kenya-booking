"""USD → KES conversion for M-Pesa collections (§4.7).

The shilling is what M-Pesa moves, so a quote priced in USD still has to be
collected in KES. The rate is not "today's rate at the moment of payment": it
is the CBK daily mean the customer was shown, stored on the booking and copied
onto every payment, so finance can tie the shilling figure back to the dollar
one months later even after the rate has moved.

``fx_rate`` (``db/schema.sql``) is append-only: one row per rate per day, with
``source`` naming where it came from (``CBK``, ``XE``, ``manual``). This module
only reads the newest row; the nightly pull that writes them is the worker's
job, described in §4.7.
"""

from __future__ import annotations

from datetime import timezone
from decimal import ROUND_HALF_UP, Decimal

import quote_service

try:  # the site stays importable without the pricing database
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None

BASE = "USD"
QUOTE = "KES"

CONNECT_TIMEOUT_SECONDS = 3


class FxRateUnavailable(RuntimeError):
    """No usable USD→KES rate: the database is down or the table is empty."""


def current_rate(base: str = BASE, quote: str = QUOTE) -> dict:
    """The newest rate row as ``{id, rate, source, fetched_at}``.

    Raises ``FxRateUnavailable`` rather than returning a guessed number: a
    payment must never be priced off an invented rate.
    """
    if psycopg is None or not quote_service.dsn():
        raise FxRateUnavailable("the pricing database is not configured")
    try:
        with psycopg.connect(
            quote_service.dsn(), connect_timeout=CONNECT_TIMEOUT_SECONDS
        ) as conn:
            row = conn.execute(
                """
                SELECT id, rate, source, fetched_at
                  FROM fx_rate
                 WHERE base_ccy = %s AND quote_ccy = %s
                 ORDER BY fetched_at DESC
                 LIMIT 1
                """,
                (base, quote),
            ).fetchone()
    except Exception as exc:  # psycopg.Error, DNS, refused socket
        raise FxRateUnavailable(str(exc)[:200]) from exc

    if row is None:
        raise FxRateUnavailable(f"no {base}/{quote} rate has been loaded")
    rate_id, rate, source, fetched_at = row
    return {
        "id": str(rate_id),
        "rate": Decimal(rate),
        "source": source,
        "fetched_at": fetched_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
    }


def shillings(usd_amount, rate, round_to: int = 1) -> int:
    """Whole KES for a USD amount at ``rate``, half-up, in ``round_to`` steps.

    M-Pesa moves whole shillings only (§4.4), so nothing smaller is ever
    requested; deposits use 10 so they follow the same KES rounding rule as a
    shilling-priced quote.
    """
    step = Decimal(round_to)
    amount = Decimal(str(usd_amount)) * Decimal(str(rate))
    rounded = (amount / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    return int(rounded)
