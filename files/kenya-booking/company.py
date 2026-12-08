"""XpressTours' own details, written down once.

The partner agreement carries the Company's address, KRA PIN and notices email,
and a partner paying commission needs the account to send it to. Those are the
same on every document, so they live here rather than being typed (or left
blank) on each one.
"""

from __future__ import annotations

FIELDS = (
    "kra_pin",
    "tra_licence",
    "bank_name",
    "bank_branch",
    "bank_account_name",
    "bank_account_number",
    "notices_email",
    "address",
)

LABELS = {
    "kra_pin": "KRA PIN",
    "tra_licence": "Tourism Regulatory Authority licence no.",
    "bank_name": "Bank",
    "bank_branch": "Branch",
    "bank_account_name": "Account name",
    "bank_account_number": "Account number",
    "notices_email": "Email for supplier notices",
    "address": "Address as it reads on agreements",
}

DEFAULTS = {
    "address": "Langata Carnivore, Nairobi",
    "notices_email": "",
}

_SELECT = "SELECT " + ", ".join(FIELDS) + " FROM company_profile WHERE id"


def blank() -> dict:
    values = {field: "" for field in FIELDS}
    values.update(DEFAULTS)
    return values


def load(db) -> dict:
    """The stored details, or the defaults before anybody has saved them."""
    try:
        row = db.execute(_SELECT).fetchone()
    except Exception:  # noqa: BLE001 - a missing table must not break a page
        row = None
    values = blank()
    if row:
        values.update({field: (row[field] or "") for field in FIELDS})
    return values


def save(db, form) -> dict:
    """Store what the office typed. Blanks are allowed: a missing licence is
    left out of the documents rather than printed as None."""
    values = {}
    for field in FIELDS:
        values[field] = " ".join(str(form.get(field) or "").split())
    if not values["address"]:
        values["address"] = DEFAULTS["address"]
    db.execute(
        """
        INSERT INTO company_profile (id, kra_pin, tra_licence, bank_name,
            bank_branch, bank_account_name, bank_account_number, notices_email,
            address, updated_at)
        VALUES (TRUE, ?, ?, ?, ?, ?, ?, ?, ?, now())
        ON CONFLICT (id) DO UPDATE SET
            kra_pin = EXCLUDED.kra_pin,
            tra_licence = EXCLUDED.tra_licence,
            bank_name = EXCLUDED.bank_name,
            bank_branch = EXCLUDED.bank_branch,
            bank_account_name = EXCLUDED.bank_account_name,
            bank_account_number = EXCLUDED.bank_account_number,
            notices_email = EXCLUDED.notices_email,
            address = EXCLUDED.address,
            updated_at = now()
        """,
        (
            values["kra_pin"],
            values["tra_licence"],
            values["bank_name"],
            values["bank_branch"],
            values["bank_account_name"],
            values["bank_account_number"],
            values["notices_email"],
            values["address"],
        ),
    )
    db.commit()
    return values


def registered_line(company) -> str:
    """"KRA PIN P051… · Tourism Regulatory Authority licence no. …" """
    parts = []
    if company.get("kra_pin"):
        parts.append(f"KRA PIN {company['kra_pin']}")
    if company.get("tra_licence"):
        parts.append(
            f"Tourism Regulatory Authority licence no. {company['tra_licence']}"
        )
    return " · ".join(parts)


def bank_line(company) -> str:
    """One sentence naming the account commission is paid into, or ''."""
    if not (company.get("bank_name") or company.get("bank_account_number")):
        return ""
    where = " ".join(
        part
        for part in (
            company.get("bank_name"),
            company.get("bank_branch"),
        )
        if part
    )
    whose = company.get("bank_account_name") or "XpressTours"
    account = company.get("bank_account_number")
    if where and account:
        return f"Commission is paid to {whose}, {where}, account {account}."
    if where:
        return f"Commission is paid to {whose}, {where}."
    return f"Commission is paid to {whose}, account {account}."


def summary(company) -> list[tuple[str, str]]:
    """The saved details as label/value pairs, for the page to show."""
    return [(LABELS[field], company.get(field) or "") for field in FIELDS]


def missing(company) -> list[str]:
    """What is still blank, in the words the office reads on the page."""
    return [
        LABELS[field]
        for field in ("kra_pin", "tra_licence", "bank_name", "bank_account_number")
        if not company.get(field)
    ]
