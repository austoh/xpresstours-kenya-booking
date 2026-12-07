"""The ready-made agreements the office sends out, written as Markdown.

Two documents live in ``docs/agreements``: the partner agreement a hotel,
camp or other supplier signs, and the note that goes to the advocate with it
for review. They are kept as plain text so the wording can be corrected in one
place, and are turned into a printable page here rather than stored twice.

Only the handful of Markdown the documents use is handled — headings,
paragraphs, bullet lists, tables, bold and italics — so there is no package to
install for it.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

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


def summary() -> list[dict]:
    """What the paperwork page needs to list the documents."""
    return [
        {field: doc[field] for field in ("key", "title", "kind", "blurb")}
        for doc in DOCUMENTS
    ]


def get(doc_key: str):
    for doc in DOCUMENTS:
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


def body_html(doc) -> str:
    """One document as the HTML the printable page shows."""
    lines = Path(doc["path"]).read_text(encoding="utf-8").splitlines()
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
    return "\n".join(out)
