"""The rate enquiries we send suppliers, kept where the office can reach them.

Two kinds of letter, one for a lodge and one for an airline. They ask for the
numbers a trip cannot be priced without: what the supplier charges us, and what
commission it pays. Writing them into the page rather than an email client means
the desk can send the letter again next season without hunting for the text, and
the sender's own name and the Company's KRA PIN and TRA licence are filled in
from what is already stored.
"""

from __future__ import annotations

PHONE = "+254 793 847 917"
EMAIL = "calitoshots@gmail.com"

_LODGE = """Good morning,

My name is {name} of XpressTours, a tour operator based in Nairobi{registered}. We sell Kenya safaris to residents and to international guests and we are adding a 3-day fly-in Masai Mara trip to our website.

Please send me the following for {property}:

1. Your net full-board rate per person per night, two adults sharing, by season, for the rest of 2026 and for 2027. Please show the season dates with the rates.
2. The agent commission you pay a Kenyan tour operator, and whether it comes off the rate as a net rate or is paid to us after the guest has stayed.
3. Whether those rates include taxes, levies and the conservancy or park fee, and which supplements are extra (Easter, peak, festive season).
4. Child rate (age bands) and the single supplement.
5. The airstrip transfer cost, Mara Serena airstrip to the lodge and back, for two guests.
6. Payment terms — deposit, balance date, and how you invoice an operator.
7. Your cancellation policy, and the latest date we can cancel or move a booking without a charge.

Our guest stays two nights and takes the lodge's shared game drives. If you can hold rooms against a confirmed guest before the deposit is paid, please say for how long.

Thank you. I will reply with the first booking as soon as I have your rates.

Kind regards,
{signature}"""

_AIRLINE = """Good morning,

My name is {name} of XpressTours, a tour operator in Nairobi{registered}. We are adding a 3-day fly-in Masai Mara trip to our website and would like to book the flights through you.

Please send me the following:

1. Return fare Wilson – Mara Serena airstrip (MRE) – Wilson, per adult, two passengers travelling together, all taxes and passenger charges included. Please give the fare by season for the rest of 2026 and for 2027 if it changes.
2. Whether the fare is the seat-in-plane fare or a private charter, and the price of each. Our guests travel with 15 kg of soft baggage per person — please confirm that is included.
3. The agent commission you pay a Kenyan tour operator, or your net fare for agents. A net fare is easier for us to quote.
4. Whether you open an agent account with monthly invoicing, and what you need from us to open one.
5. The difference between a resident and a non-resident fare, if there is one. Our website quotes residents in shillings and international guests in dollars, so I need both.
6. Booking lead time and your change and cancellation terms, including the last date we can move a guest without a charge.
7. The flight times on the Wilson – Mara Serena route, so the trip can say when the guest leaves and returns.

Our first bookings would be for two adults, two nights at the lodge, with a guest arriving from Nairobi on day one and returning on day three.

Thank you. A short rate sheet is enough — I do not need a full brochure.

Kind regards,
{signature}"""

DRAFTS = (
    {
        "key": "mara-serena",
        "title": "Mara Serena — net full board and commission",
        "to": "reservation.africa@serenahotels.com",
        "cc": "mara@serenahotels.com",
        "subject": "Net full-board rates and agent commission — Mara Serena, 2026 and 2027",
        "body": _LODGE,
        "values": {"property": "Mara Serena Safari Lodge"},
        "note": (
            "The group inbox replies from Nairobi. The lodge's own address is on "
            "the copy line, so a property-level answer reaches you too."
        ),
    },
    {
        "key": "safarilink",
        "title": "Safarilink — Wilson to Mara Serena fares",
        "to": "res@flysafarilink.com",
        "cc": "",
        "subject": "Wilson – Mara Serena return fares and agent commission — XpressTours",
        "body": _AIRLINE,
        "values": {},
        "note": "Station desk: +254 730 888 000.",
    },
    {
        "key": "airkenya",
        "title": "AirKenya Express — Wilson to Mara Serena fares",
        "to": "resvns@airkenya.com",
        "cc": "",
        "subject": "Wilson – Mara Serena return fares and agent commission — XpressTours",
        "body": _AIRLINE,
        "values": {},
        "note": "Also +254 111 643 379.",
    },
    {
        "key": "skyward",
        "title": "Skyward Express — Wilson to Mara Serena fares",
        "to": "reservations@skywardairlines.co.ke",
        "cc": "",
        "subject": "Wilson – Mara Serena return fares and agent commission — XpressTours",
        "body": _AIRLINE,
        "values": {},
        "note": (
            "The airline rebranded from Skyward Express, so older papers still "
            "show @skywardexpress.co.ke. If this address bounces, call "
            "+254 709 786 000 and ask which inbox reservations reads."
        ),
    },
)


def registered_line(company: dict) -> str:
    """" (KRA PIN …, TRA licence …)" or nothing when neither is on file."""
    parts = []
    if (company.get("kra_pin") or "").strip():
        parts.append(f"KRA PIN {company['kra_pin'].strip()}")
    if (company.get("tra_licence") or "").strip():
        parts.append(f"TRA licence {company['tra_licence'].strip()}")
    return f" ({', '.join(parts)})" if parts else ""


def missing(company: dict, signer: str) -> list[str]:
    """What has to be on file before an enquiry can go out under our name."""
    gaps = []
    if not (signer or "").strip():
        gaps.append("your name (sign in with your own account, or fill it in)")
    if not (company.get("kra_pin") or "").strip():
        gaps.append("KRA PIN")
    if not (company.get("tra_licence") or "").strip():
        gaps.append("TRA licence number")
    if not (company.get("address") or "").strip():
        gaps.append("company address")
    return gaps


def rendered(company: dict, signer: str) -> list[dict]:
    """Every draft, with the Company's details and the sender's name filled in."""
    signature = "\n".join(
        part
        for part in (
            (signer or "").strip(),
            f"XpressTours — {(company.get('address') or '').strip()}",
            f"{PHONE} · {EMAIL}",
        )
        if part
    )
    filled = {
        "name": (signer or "").strip() or "[your name]",
        "registered": registered_line(company),
        "signature": signature,
    }
    out = []
    for draft in DRAFTS:
        values = {**filled, **draft["values"]}
        out.append(
            {
                **draft,
                "subject": draft["subject"].format(**values),
                "body": draft["body"].format(**values),
            }
        )
    return out


def find(key: str) -> dict | None:
    return next((draft for draft in DRAFTS if draft["key"] == key), None)
