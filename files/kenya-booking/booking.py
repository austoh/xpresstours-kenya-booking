"""Booking-time side effects — promo redemption (§6.6).

``pricing.build_quote`` validates a code and prices the discount, but a quote is
read-only and may be abandoned, so no redemption is consumed until a booking is
actually created. This module is that step: re-validate against the catalog,
then claim one redemption with a single guarded UPDATE.

Why the UPDATE is what makes the limit safe under concurrency:

* Two bookings for the last redemption both pass re-validation. Validation is a
  read; it cannot reserve anything.
* Both then run ``UPDATE ... WHERE redeemed_count < max_redemptions``, which
  takes a row lock. The second transaction blocks on that lock.
* When the first commits, PostgreSQL re-evaluates the WHERE clause against the
  committed row for the waiting statement. It now sees ``redeemed_count =
  max_redemptions`` and updates zero rows, so that booking raises
  ``PROMO_EXHAUSTED`` and its transaction rolls back — no inventory or money is
  consumed for a discount that was not granted.

Per-customer limits (``max_per_customer``) are not enforced here: they need a
``promo_redemption`` row per booking, and the schema notes that table arrives
with the first B2C promo.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pricing

# §6.6, verbatim in shape. The window test is on the same clock used for the
# re-validation, so the two checks can never disagree about "now".
_CLAIM_SQL = """
UPDATE promo_code
   SET redeemed_count = redeemed_count + 1
 WHERE id = %s::uuid
   AND is_active
   AND %s BETWEEN valid_from AND valid_to
   AND (max_redemptions IS NULL OR redeemed_count < max_redemptions)
RETURNING redeemed_count
"""


def redeem_promo(
    conn,
    quote: dict[str, Any],
    *,
    at: datetime | None = None,
    commit: bool = False,
) -> int:
    """Claim one redemption for this quote. Returns the new ``redeemed_count``.

    Call it inside the booking transaction, before the booking row is written:
    if it raises, everything else in that transaction must roll back. Pass
    ``commit=True`` only when the redemption is the whole unit of work (CLI,
    tests); the API should leave transaction control to the caller.

    Raises ``pricing.PricingError`` with the spec's promo codes. A quote with no
    promo is a no-op and returns 0.
    """
    promo_echo = quote.get("promo")
    if not promo_echo:
        return 0

    moment = at or datetime.now(timezone.utc)

    # Clear, specific errors for the "changed since quoting" cases (inactive,
    # expired, scope or minimum-spend edited). The UPDATE below is still the
    # authority on how many redemptions are left.
    promo = pricing.validate_promo(conn, quote, at=moment)

    cursor = conn.cursor()
    cursor.execute(_CLAIM_SQL, (str(promo["id"]), moment))
    row = cursor.fetchone()
    if row is None:
        raise pricing.PricingError(
            "PROMO_EXHAUSTED",
            f"Promo code {promo_echo['code']} has just been fully redeemed. "
            "Re-quote without it to continue.",
            {"promo_code": promo_echo["code"]},
        )
    if commit:
        conn.commit()
    return int(row[0])
