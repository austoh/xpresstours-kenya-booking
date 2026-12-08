"""The ready-made agreements the office sends out, written as Markdown.

The documents live in ``docs/agreements``: the partner agreement a hotel, camp
or other supplier signs, the note that goes to the advocate with it for review,
and the letters, contracts and emails that go with them. One job description
per role is written from the Accounts page's own wording rather than kept as a
file, so it cannot drift from the job the site knows about. They are kept as plain text so the wording can be corrected in one
place, and are turned into a printable page here rather than stored twice.

Only the handful of Markdown the documents use is handled — headings,
paragraphs, bullet lists, tables, bold and italics — so there is no package to
install for it.
"""

from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import staff_records
import team

HERE = Path(__file__).resolve().parent

DOCUMENTS = (
    {
        "key": "partner-agreement",
        "title": "Partner agreement — hotels, camps and suppliers",
        "kind": "Agreement a hotel, camp or supplier signs",
        "blurb": (
            "One agreement for hotels, camps, lodges, transport operators and other "
            "suppliers — commission, rates, cancellations, payment, data protection "
            "and the schedules. The blanks are filled in with the supplier's details "
            "before it is sent."
        ),
        "path": HERE / "docs" / "agreements" / "partner-agreement.md",
        "filename": "xpresstours-partner-agreement.html",
    },
    {
        "key": "supplier-summary",
        "title": "Partner summary — the one page for suppliers",
        "kind": "The summary a supplier is given",
        "blurb": (
            "The one-page summary that goes to a hotel, camp or supplier with the "
            "agreement: how the arrangement works, commission, weekly payment, "
            "cancellations, guest details and what you ask of them. One page, so it "
            "actually gets read."
        ),
        "path": HERE / "docs" / "agreements" / "supplier-summary.md",
        "filename": "xpresstours-partner-summary-suppliers.html",
    },
    {
        "key": "email-to-supplier",
        "title": "Email to a new supplier",
        "kind": "The covering email for the two documents",
        "blurb": (
            "The short email that sends the summary and the agreement to a hotel, "
            "camp or supplier: why we're writing, what is attached, what to do with "
            "it and how to reach you. Blanks for the name and the commission."
        ),
        "path": HERE / "docs" / "agreements" / "email-to-supplier.md",
        "filename": "xpresstours-email-to-supplier.html",
    },
    {
        "key": "employment-contract",
        "title": "Employment contract — new staff",
        "kind": "Contract a new employee signs",
        "blurb": (
            "The standard contract for a new member of staff: the job, probation, "
            "hours, pay and statutory deductions, leave, confidentiality and guest "
            "data, notice and how a dispute is raised. Job and pay are left blank "
            "for each person."
        ),
        "path": HERE / "docs" / "agreements" / "employment-contract.md",
        "filename": "xpresstours-employment-contract.html",
    },
    {
        "key": "confidentiality-undertaking",
        "title": "Confidentiality undertaking — new staff",
        "kind": "Undertaking a new employee signs",
        "blurb": (
            "The undertaking a new member of staff signs with the contract: what "
            "counts as confidential here — guest details, supplier net rates and our "
            "prices — what they will and will not do with it, how long it lasts and "
            "what happens if it is broken."
        ),
        "path": HERE / "docs" / "agreements" / "confidentiality-undertaking.md",
        "filename": "xpresstours-confidentiality-undertaking.html",
    },
    {
        "key": "email-to-new-hire",
        "title": "Email to a new member of staff",
        "kind": "The covering email for the two starter documents",
        "blurb": (
            "The welcome email that sends the contract and the undertaking: what "
            "to fill in, that we need a signed copy back before the first day, what "
            "to bring, and the terms in a short paragraph. Blanks for the name, the "
            "start date and the probation length."
        ),
        "path": HERE / "docs" / "agreements" / "email-to-new-hire.md",
        "filename": "xpresstours-email-to-new-hire.html",
    },
    {
        "key": "advocate-engagement",
        "title": "Engagement letter — your advocate",
        "kind": "Letter engaging the law firm",
        "blurb": (
            "The short letter that engages your lawyer to review the agreement: what "
            "they read, what is outside the job, what they deliver, the fee, "
            "confidentiality and how either side ends it. The fee and timescale are "
            "left blank to agree with the firm."
        ),
        "path": HERE / "docs" / "agreements" / "advocate-engagement.md",
        "filename": "xpresstours-engagement-letter-advocate.html",
    },
    {
        "key": "note-to-advocate",
        "title": "Note to your advocate — partner agreement",
        "kind": "Covering note for the lawyer",
        "blurb": (
            "The note that goes to your advocate with the agreement: the eight "
            "points you want a view on, in the order they worry you most, plus the "
            "questions on execution and fees."
        ),
        "path": HERE / "docs" / "agreements" / "note-to-advocate.md",
        "filename": "xpresstours-note-to-advocate.html",
    },
)


def _role_markdown(slug: str) -> str:
    """One job description, written from the wording the Accounts page holds."""
    label = team.JOB_ROLES.get(slug, slug)
    briefing = staff_records.BRIEFINGS.get(team.JOB_BRIEFINGS.get(slug), "")
    return f"""# Job description — {label}

**XpressTours · Langata Carnivore, Nairobi · +254 793 847 917 · calitoshots@gmail.com**

Job title: {label}. This description forms part of the employment contract.

## The job

The Employee holds the job of {label}, works with the office in Nairobi, and reports to the owner on anything that changes a guest's trip or its price.

## Why the job exists

{team.JOB_NOTES.get(slug, '')}

## What it covers

{team.JOB_ACCESS.get(slug, '')}

## Bookings and briefings

{briefing}

The briefing is read before the day it covers, and anything in it that does not match the booking is raised with the office.

## Hours and place of work

The base is the office in Nairobi, and the work also takes place wherever the Company's trips go — early starts, weekends and public holidays included.

## Standards expected of the holder

- Guests, suppliers and colleagues are treated courteously, and questions answered the same day.
- Guest details stay confidential, handled as the Data Protection Act, 2019 allows.
- Anything affecting a guest's trip or its price is raised with the office before it is promised.
- Company property and the crew briefing are the tools of the job, handed back at the end.

## Review

Reviewed when the job changes on the Accounts page, and at least once a year.

## Signed

| For XpressTours | For the job holder |
| --- | --- |
| Name: ____________________ | Name: ____________________ |
| Title: ____________________ | Title: ____________________ |
| Signature: ________________ | Signature: ________________ |
| Date: ____________________ | Date: ____________________ |

*This is the description the employment contract refers to. It is not legal advice.*
"""


# One for every job on the Accounts page, so a new hire is sent the one that
# matches their job.
ROLE_DOCS = tuple(
    {
        "key": f"job-{slug}",
        "title": f"Job description — {label}",
        "kind": "The description that goes with the contract",
        "blurb": team.JOB_ACCESS.get(slug, ""),
        "markdown": _role_markdown(slug),
        "filename": f"xpresstours-job-description-{slug}.html",
    }
    for slug, label in team.JOB_ROLES.items()
)


# Written for the pack rather than sent on its own, so it is not listed with
# the documents on the paperwork page.
PACK_ONLY = (
    {
        "key": "covering-letter",
        "title": "Covering letter",
        "kind": "From XpressTours to a hotel, camp or supplier",
        "blurb": "",
        "path": HERE / "docs" / "agreements" / "covering-letter.md",
        "filename": "xpresstours-covering-letter.html",
    },
)

# The documents a hotel is sent, in the order the supplier reads them.
SUPPLIER_PACK = (
    "covering-letter",
    "email-to-supplier",
    "supplier-summary",
    "partner-agreement",
)

# What one new member of staff is given, in the order they read it. The job
# description is filled in from the role the pack is for.
NEW_STAFF_PACK = (
    "email-to-new-hire",
    "job-{role}",
    "employment-contract",
    "confidentiality-undertaking",
)


def default_role() -> str:
    """The role the new-staff pack starts on."""
    return next(iter(team.JOB_ROLES), "")


def new_staff_pack(role: str, company=None) -> list[dict]:
    """The pack for one job: welcome email, job description, contract, undertaking."""
    if role not in team.JOB_ROLES:
        return []
    return pack([doc_key.format(role=role) for doc_key in NEW_STAFF_PACK], company)


def summary() -> list[dict]:
    """What the paperwork page needs to list the documents."""
    return [
        {field: doc[field] for field in ("key", "title", "kind", "blurb")}
        for doc in DOCUMENTS
    ]


def roles() -> list[dict]:
    """The job descriptions, one per role."""
    return [
        {field: doc[field] for field in ("key", "title", "kind", "blurb")}
        for doc in ROLE_DOCS
    ]


# ------------------------------------------------------------------ filling
#
# The partner documents are written with blanks — the hotel's name, its county,
# the commission and the date — so the same words work for every supplier. When
# the office has the details on file, from a visit or from a hotel account, the
# blanks are filled in and the pack is ready to stamp and sign.

BLANK = "______________________________"
DATE_BLANKS = "\uff08/fill\uff09"
_DATE_LINE = "\u2026"


def _filled_date(day) -> str:
    """2 December 2026 — how the date line reads once it is filled in."""
    if not day:
        return ""
    if hasattr(day, "strftime"):
        return day.strftime("%-d %B %Y")
    try:
        return date.fromisoformat(str(day)).strftime("%-d %B %Y")
    except ValueError:
        return ""


def _fill_covering_letter(text: str, values: dict) -> str:
    name = values.get("name") or ""
    if name:
        text = text.replace(f"and {BLANK}**", f"and {name}**")
        text = text.replace(f"\n{BLANK}\n", f"\n{name}\n", 1)
    where = values.get("county") or ""
    if where:
        text = text.replace(f"\n{BLANK}\n", f"\n{where}\n", 1)
    contact = values.get("contact_name") or ""
    if contact:
        text = text.replace("Dear ____________________,", f"Dear {contact},")
    commission = values.get("commission") or ""
    if commission:
        text = text.replace("commission is ______%", f"commission is {commission}%")
    when = _filled_date(values.get("day"))
    if when:
        text = text.replace("______ / ______ / 20______", when, 1)
    return text


def _fill_partner_agreement(text: str, values: dict) -> str:
    name = values.get("name") or ""
    if name:
        text = text.replace(f"Between XpressTours and {BLANK}", f"Between XpressTours and {name}")
        text = text.replace(f"**(2) {BLANK}**", f"**(2) {name}**")
    address = (values.get("address") or "").strip()
    if address:
        # The party lines read "(1) XpressTours, of ____" and "(2) Name, of
        # ____, KRA PIN ____" — only the supplier's own address is known, so
        # the replacement is anchored on the words that follow it.
        text = text.replace(
            f"registered in Kenya, of {BLANK}, KRA PIN",
            f"registered in Kenya, of {address}, KRA PIN",
        )
    rows = {
        "Supplier name": name,
        "What it is (hotel, camp, lodge, transport, activity, other)": values.get("kind"),
        "Address or place of business": values.get("address"),
        "County": values.get("county"),
        "Supplier contact for Bookings (name, role, phone, email)": values.get("contact_line"),
        "Supplier notices email": values.get("email"),
    }
    for label, value in rows.items():
        value = (value or "").strip()
        if value:
            text = text.replace(f"| {label} | {BLANK} |", f"| {label} | {value} |")
    commission = values.get("commission") or ""
    if commission:
        text = text.replace("Commission of **______%**", f"Commission of **{commission}%**")
        text = text.replace(
            "- **Commission:** ______% of Booking Value",
            f"- **Commission:** {commission}% of Booking Value",
        )
    when = _filled_date(values.get("day"))
    if when:
        text = text.replace("made on ______ / ______ / 20______", f"made on {when}", 1)
    return text


def partner_pack(values: dict, company=None) -> list[dict]:
    """The three documents a supplier is given, with what is known filled in."""
    out = []
    for doc_key in ("covering-letter", "supplier-summary", "partner-agreement"):
        doc = get(doc_key)
        if doc is None:
            continue
        text = doc["markdown"] if "markdown" in doc else Path(doc["path"]).read_text(encoding="utf-8")
        if doc_key == "covering-letter":
            text = _fill_covering_letter(text, values)
        elif doc_key == "partner-agreement":
            text = _fill_partner_agreement(text, values)
        filled = {**doc, "markdown": text}
        out.append({"doc": filled, "body": body_html(filled, company)})
    return out


def pack(keys=SUPPLIER_PACK, company=None) -> list[dict]:
    """A pack of documents, each ready for the printable page."""
    found = [get(doc_key) for doc_key in keys]
    return [
        {"doc": doc, "body": body_html(doc, company)}
        for doc in found
        if doc is not None
    ]


def get(doc_key: str):
    for doc in DOCUMENTS + PACK_ONLY + ROLE_DOCS:
        if doc["key"] == doc_key:
            return doc
    return None


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # A lone *...* is italics; the underscores and stars in the blanks are left alone.
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    return text


def _table(rows: list[str]) -> str:
    cells = [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]
    head = None
    if len(cells) >= 2 and set("".join(cells[1])) <= set("-: "):
        head, body = cells[0], cells[2:]
    else:
        body = cells
    parts = []
    if head:
        parts.append(
            "<thead><tr>"
            + "".join(f"<th>{_inline(cell)}</th>" for cell in head)
            + "</tr></thead>"
        )
    parts.append(
        "<tbody>"
        + "".join(
            "<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in row) + "</tr>"
            for row in body
        )
        + "</tbody>"
    )
    return '<table class="doc-table">' + "".join(parts) + "</table>"


def _company_fill(text: str, company) -> str:
    """Put XpressTours' own details where a document names the Company.

    The office writes the KRA PIN, the tourism licence and the bank account once,
    and every agreement that names the Company carries them: the party line of
    the partner agreement, the notices email in Schedule A, and the sign-off of
    the covering letter, so a hotel paying commission knows where it goes.
    """
    if not company:
        return text
    address = (company.get("address") or "").strip()
    pin = (company.get("kra_pin") or "").strip()
    licence = (company.get("tra_licence") or "").strip()
    email = (company.get("notices_email") or "").strip()

    if address:
        text = text.replace(
            f"of {BLANK}, Kenya, KRA PIN", f"of {address}, Kenya, KRA PIN"
        )
        text = text.replace(
            "XpressTours, of Langata Carnivore, Nairobi", f"XpressTours, of {address}"
        )
    if pin:
        # The party-line blanks are a short line, not the long one the schedules
        # use, so they are matched on their own length.
        text = text.replace(
            "Kenya, KRA PIN " + "_" * 14, f"Kenya, KRA PIN {pin}"
        )
    if email:
        text = text.replace(
            f"| Company notices email | {BLANK} |",
            f"| Company notices email | {email} |",
        )

    registered = " · ".join(
        part
        for part in (
            f"KRA PIN {pin}" if pin else "",
            f"Tourism Regulatory Authority licence no. {licence}" if licence else "",
        )
        if part
    )
    if registered:
        # The employment contract and the engagement letter name the Company in
        # one fixed line; the registration sits at the end of it.
        text = text.replace(
            "· +254 793 847 917 · calitoshots@gmail.com (the",
            f"· +254 793 847 917 · calitoshots@gmail.com · {registered} (the",
        )

    bank = _bank_sentence(company)
    # The covering letter's sign-off carries the registration and the account.
    sign = "\nXpressTours\n\n+254 793 847 917 · calitoshots@gmail.com"
    if sign in text:
        name_line = "XpressTours" + (f" · {registered}" if registered else "")
        block = f"\n{name_line}\n\n+254 793 847 917 · calitoshots@gmail.com"
        if bank:
            block += f"\n\n{bank}"
        text = text.replace(sign, block, 1)
    return text


def _bank_sentence(company) -> str:
    """Where commission is paid, in one sentence, or '' when it is not known."""
    name = (company.get("bank_name") or "").strip()
    branch = (company.get("bank_branch") or "").strip()
    holder = (company.get("bank_account_name") or "").strip()
    number = (company.get("bank_account_number") or "").strip()
    if not (name or number):
        return ""
    where = ", ".join(part for part in (name, branch) if part)
    whose = holder or "XpressTours"
    if where and number:
        return f"Commission is paid to {whose}, {where}, account {number}."
    if where:
        return f"Commission is paid to {whose}, {where}."
    return f"Commission is paid to {whose}, account {number}."


def body_html(doc, company=None) -> str:
    """One document as the HTML the printable page shows."""
    text = (
        doc["markdown"]
        if "markdown" in doc
        else Path(doc["path"]).read_text(encoding="utf-8")
    )
    text = _company_fill(text, company)
    lines = text.splitlines()
    out: list[str] = []
    para: list[str] = []
    bullets: list[str] = []
    table: list[str] = []

    def flush_para() -> None:
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    def flush_bullets() -> None:
        if bullets:
            out.append(
                "<ul>"
                + "".join(f"<li>{_inline(bullet)}</li>" for bullet in bullets)
                + "</ul>"
            )
            bullets.clear()

    def _keep_signature_with_heading() -> None:
        """The signature heading and its table travel together on the page.

        A heading stranded at the foot of a page with the table overleaf is the
        usual paper artefact, so the last heading and the last table are wrapped
        in one block the printer will not split.
        """
        for i in range(len(out) - 1, 0, -1):
            if out[i].startswith('<table class="doc-table">') and out[
                i - 1
            ].startswith("<h2>"):
                heading, table = out[i - 1], out[i]
                out[i - 1 : i + 1] = [f'<div class="sign-block">{heading}{table}</div>']
                return

    def flush_table() -> None:
        if table:
            out.append(_table(table))
            table.clear()

    for raw in lines:
        line = raw.strip()
        if line.startswith("|"):
            flush_para()
            flush_bullets()
            table.append(line)
            continue
        flush_table()
        if not line:
            flush_para()
            flush_bullets()
            continue
        if line.startswith("- "):
            flush_para()
            bullets.append(line[2:])
            continue
        flush_bullets()
        if line.startswith("### "):
            flush_para()
            out.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            flush_para()
            out.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            # The page prints the title above the document, so the first
            # heading is not repeated in the body.
            flush_para()
        else:
            para.append(line)
    flush_para()
    flush_bullets()
    flush_table()
    _keep_signature_with_heading()
    return "\n".join(out)
