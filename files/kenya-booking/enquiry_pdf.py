"""One printable PDF of the written price enquiries.

The letters are written and kept as plain text, one file per property, in a
folder beside the site. This module turns that folder into a single A4 PDF to
carry on visits: a cover, a contents list, then one letter per page with a few
ruled lines at the foot for what the property says at the meeting.

Nothing here invents a rate or a contact: every line comes from the letter file
that the live check produced.

    python enquiry_pdf.py [letters folder] [output PDF]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONT = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
FONT_ITALIC = "DejaVuSans-Oblique"

for _name, _file in (
    (FONT, "DejaVuSans.ttf"),
    (FONT_BOLD, "DejaVuSans-Bold.ttf"),
    (FONT_ITALIC, "DejaVuSans-Oblique.ttf"),
):
    _path = FONT_DIR / _file
    if _path.exists():
        pdfmetrics.registerFont(TTFont(_name, str(_path)))
pdfmetrics.registerFontFamily(
    FONT, normal=FONT, bold=FONT_BOLD, italic=FONT_ITALIC, boldItalic=FONT_BOLD
)

INK = colors.HexColor("#1a1a1d")
SOFT = colors.HexColor("#5c5c66")
ACCENT = colors.HexColor("#2f6b54")
LINE = colors.HexColor("#dfe1dd")

MARGIN = 16 * mm
ADDRESS = "XpressTours · Langata Carnivore, Nairobi · +254 793 847 917 · calitoshots@gmail.com"

TITLE = ParagraphStyle("title", fontName=FONT_BOLD, fontSize=20, leading=25, textColor=INK, spaceAfter=6)
SUB = ParagraphStyle("sub", fontName=FONT, fontSize=10.5, leading=15, textColor=SOFT, spaceAfter=4)
NAME = ParagraphStyle("name", fontName=FONT_BOLD, fontSize=15, leading=19, textColor=INK, spaceAfter=1)
META = ParagraphStyle("meta", fontName=FONT, fontSize=8.4, leading=11.5, textColor=SOFT)
SUBJECT = ParagraphStyle("subject", fontName=FONT_BOLD, fontSize=10, leading=13.5, textColor=ACCENT, spaceAfter=8)
BODY = ParagraphStyle("body", fontName=FONT, fontSize=9.3, leading=13.1, textColor=INK, spaceAfter=6)
ITEM = ParagraphStyle("item", parent=BODY, leftIndent=15, firstLineIndent=-11, spaceAfter=3.5)
HEAD = ParagraphStyle("head", fontName=FONT_BOLD, fontSize=9, leading=12, textColor=INK, spaceAfter=2)
NOTE = ParagraphStyle("note", fontName=FONT_ITALIC, fontSize=8.2, leading=11.5, textColor=SOFT)
CONTENTS = ParagraphStyle("contents", fontName=FONT, fontSize=8.6, leading=12.4, textColor=INK)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def read_letter(path: Path) -> dict:
    """One letter file: its four header lines, its subject and its body."""
    raw = path.read_text(encoding="utf-8")
    header, _, body = raw.partition("\n\n")
    fields = {}
    for line in header.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip().lower()] = value.strip()
    subject = ""
    blocks = [block.strip() for block in body.split("\n\n") if block.strip()]
    if blocks and blocks[0].lower().startswith("subject:"):
        subject = blocks.pop(0)[len("subject:"):].strip()
    # "Name (kind, area)" — a name may itself hold brackets, so the kind is the
    # last bracket group on the line.
    title = fields.get("property") or path.stem
    name, where = title, ""
    if title.endswith(")") and " (" in title:
        head, _, tail = title.rpartition(" (")
        name, where = head.strip(), tail[:-1].strip()
    return {
        "name": name,
        "where": where,
        "email": fields.get("to", ""),
        "phone": fields.get("phone", ""),
        "website": fields.get("website read", ""),
        "subject": subject,
        "blocks": blocks,
        "file": path.name,
    }


def _number(text: str) -> list:
    """A numbered request becomes a hanging-indent paragraph."""
    out = []
    for line in text.split("\n"):
        match = re.match(r"^(\d+)\.\s+(.*)$", line.strip())
        if match:
            out.append(Paragraph(f"<b>{match.group(1)}.</b>&nbsp;&nbsp;{_escape(match.group(2))}", ITEM))
        elif line.strip():
            out.append(Paragraph(_escape(line.strip()), BODY))
    return out


def _letter(letter: dict) -> list:
    story = [
        Paragraph(_escape(letter["name"]), NAME),
        Paragraph(
            _escape(letter["where"]) + " &nbsp;·&nbsp; "
            + _escape(letter["email"] or "no email on file")
            + (" &nbsp;·&nbsp; " + _escape(letter["phone"]) if letter["phone"] else ""),
            META,
        ),
        Spacer(1, 7),
    ]
    if letter["subject"]:
        story.append(Paragraph(_escape(letter["subject"]), SUBJECT))
    for block in letter["blocks"]:
        story.extend(_number(block))
    story.extend(
        [
            Spacer(1, 6),
            Paragraph("Notes from the visit", HEAD),
        ]
    )
    lines = Table([[""]] * 3, colWidths=[168 * mm], rowHeights=[7.5 * mm] * 3)
    lines.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9cdc7")),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(lines)
    return story


def _contents(letters: list) -> list:
    rows = [[Paragraph("<b>#</b>", META), Paragraph("<b>Property</b>", META),
             Paragraph("<b>Send to</b>", META), Paragraph("<b>Where</b>", META)]]
    for index, letter in enumerate(letters, start=1):
        rows.append(
            [
                Paragraph(str(index), CONTENTS),
                Paragraph(_escape(letter["name"]), CONTENTS),
                Paragraph(_escape(letter["email"] or letter["phone"] or "—"), CONTENTS),
                Paragraph(_escape(letter["where"]), CONTENTS),
            ]
        )
    table = Table(
        rows,
        colWidths=[10 * mm, 74 * mm, 55 * mm, 39 * mm],
        repeatRows=1,
        rowHeights=None,
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, SOFT),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, LINE),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return [table]


def _sheet(canvas, doc) -> None:
    width, height = A4
    canvas.saveState()
    canvas.setFont(FONT, 7.2)
    canvas.setFillColor(SOFT)
    canvas.drawString(MARGIN, 12 * mm, ADDRESS)
    canvas.drawRightString(width - MARGIN, 12 * mm, f"{doc.page}")
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.4)
    canvas.line(MARGIN, 17 * mm, width - MARGIN, 17 * mm)
    canvas.restoreState()


def build(folder: Path, target: Path) -> int:
    files = sorted(folder.glob("*.txt"))
    letters = [read_letter(path) for path in files]
    if not letters:
        raise SystemExit(f"No letters in {folder}")

    document = BaseDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=20 * mm,
        bottomMargin=22 * mm,
        title="XpressTours — price enquiries",
        author="XpressTours",
        subject="Written room-rate enquiries to properties whose pages show no price",
        creator="XpressTours",
    )
    frame = Frame(
        MARGIN,
        22 * mm,
        A4[0] - 2 * MARGIN,
        A4[1] - 42 * mm,
        id="body",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    document.addPageTemplates([PageTemplate(id="sheet", frames=[frame], onPage=_sheet)])

    story = [
        Spacer(1, 18 * mm),
        Paragraph("Price enquiries to properties", TITLE),
        Paragraph("One letter each, for the properties whose own page shows no room price.", SUB),
        Spacer(1, 4),
        Paragraph(f"{len(letters)} letters · written 13 December 2026", SUB),
        Spacer(1, 10 * mm),
        Paragraph("How to use this book", HEAD),
        Paragraph(
            "Each letter starts on its own page. Before you leave, write your name, phone "
            "and email in the line at the foot of the letter you are taking. After the "
            "visit, use the ruled lines to write what the property said, and put the same "
            "figures on the room rates page in the office.",
            BODY,
        ),
        Paragraph(
            "A rate given by phone or in person is not a rate we can publish. Ask for it "
            "again in writing before it goes on the site.",
            BODY,
        ),
        Paragraph(
            "The letters ask the same nine questions, so the answers compare: double room "
            "bed and breakfast, board rates, room types, child rate, 2027 seasons, what the "
            "rate covers, agent terms, cancellation, and a booking contact.",
            BODY,
        ),
        Spacer(1, 6),
        Paragraph(
            "Three airlines in this book get a fare letter instead of a room letter: "
            "Kenya Airways, Jambojet and Skyward Express.",
            NOTE,
        ),
        PageBreak(),
        Paragraph("Contents", TITLE),
        Spacer(1, 4),
    ]
    story.extend(_contents(letters))

    for letter in letters:
        story.append(PageBreak())
        story.extend(_letter(letter))

    document.build(story)
    return len(letters)


def main() -> int:
    root = Path(__file__).resolve().parent
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else root.parent / "no-price-enquiries"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else folder / "xpresstours-price-enquiries.pdf"
    count = build(folder, target)
    print(f"{count} letters -> {target} ({target.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
