"""The packs as real PDF files.

The printable page and this file show the same documents by the same rules: the
HTML that :mod:`agreement_docs` already produces is read back block by block and
drawn with reportlab, so the PDF cannot drift away from what "Print or save as
PDF" shows. A4, 16mm margins, the brand and draft stamp on every sheet, and each
document in a pack starting on a fresh one.

reportlab is the only PDF package used: it needs nothing installed on the
server beyond itself, unlike the HTML-to-PDF tools that want a browser or a
handful of system libraries.
"""

from __future__ import annotations

from html.parser import HTMLParser
from io import BytesIO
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

# A font of our own rather than one of the standard PDF fonts: the documents use
# curly apostrophes, dashes and tick boxes, and those are dropped or drawn as
# empty boxes by Helvetica.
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
WARN = colors.HexColor("#b1552a")

MARGIN = 16 * mm
TOP_OF_TEXT = 26 * mm
FOOTER_ROOM = 18 * mm

ADDRESS = "XpressTours · Langata Carnivore, Nairobi · +254 793 847 917 · calitoshots@gmail.com"

TITLE = ParagraphStyle("title", fontName=FONT_BOLD, fontSize=16.5, leading=20, textColor=INK, spaceAfter=2)
KIND = ParagraphStyle(
    "kind", fontName=FONT_BOLD, fontSize=7.2, leading=10, textColor=SOFT, spaceAfter=10
)
H2 = ParagraphStyle(
    "h2", fontName=FONT_BOLD, fontSize=10, leading=13, textColor=INK,
    spaceBefore=9, spaceAfter=2.5, keepWithNext=1,
)
H3 = ParagraphStyle(
    "h3", fontName=FONT_BOLD, fontSize=9.6, leading=12.5, textColor=INK,
    spaceBefore=7, spaceAfter=2, keepWithNext=1,
)
BODY = ParagraphStyle(
    "body", fontName=FONT, fontSize=9.4, leading=13.6, textColor=INK,
    spaceAfter=5, allowWidows=0, allowOrphans=0,
)
BULLET = ParagraphStyle(
    "bullet", parent=BODY, leftIndent=13, bulletIndent=2, bulletFontSize=9.4, spaceAfter=2.5
)
CELL = ParagraphStyle("cell", fontName=FONT, fontSize=8.6, leading=11.5, textColor=INK)
CELL_HEAD = ParagraphStyle(
    "cellhead", fontName=FONT_BOLD, fontSize=7.2, leading=10, textColor=SOFT
)
# A table with six or seven columns has narrow ones, so its heading is set a
# little smaller to keep words like "Commissionable" whole.
CELL_HEAD_WIDE = ParagraphStyle(
    "cellheadwide", fontName=FONT_BOLD, fontSize=6.3, leading=8.8, textColor=SOFT
)
CELL_WIDE = ParagraphStyle("cellwide", fontName=FONT, fontSize=8.1, leading=11, textColor=INK)


class _Blocks(HTMLParser):
    """Reads the printable HTML back into headings, paragraphs, lists and tables."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.blocks: list[tuple] = []
        self.group: list[tuple] | None = None
        self.text: list[str] = []
        self.mode: str | None = None
        self.items: list[str] | None = None
        self.ordered = False
        self.list_start = 1
        self.table: dict | None = None
        self.cell_head = False

    # -- collecting -----------------------------------------------------
    def _open(self, mode: str) -> None:
        self.text = []
        self.mode = mode

    def _emit(self, block: tuple) -> None:
        if self.group is not None:
            self.group.append(block)
        else:
            self.blocks.append(block)

    # -- html.parser ----------------------------------------------------
    # html.escape writes a quote as &#x27; and the parser hands entity
    # references over one at a time, so they are put back here. Only the
    # three characters that would look like markup stay escaped.
    _KEEP_ESCAPED = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}

    def handle_charref(self, name: str) -> None:
        if self.mode is None:
            return
        try:
            code = int(name[1:], 16) if name[:1].lower() == "x" else int(name)
            character = chr(code)
        except ValueError:
            return
        self.text.append(self._KEEP_ESCAPED.get(character, character))

    def handle_entityref(self, name: str) -> None:
        if self.mode is None:
            return
        character = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}.get(name)
        if character is None:
            return
        self.text.append(self._KEEP_ESCAPED.get(character, character))

    def handle_data(self, data: str) -> None:
        # html.escape writes apostrophes as &#x27;, which the PDF paragraph
        # parser does not read back, so they are turned into plain ones here.
        # The other entities (&amp;, &lt;) stay escaped for that same parser.
        if self.mode is not None:
            self.text.append(data.replace("&#x27;", "'").replace("&apos;", "'"))

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("p", "h2", "h3", "li"):
            self._open(tag)
        elif tag in ("ul", "ol"):
            # The interview sheets number their questions; a numbered list must
            # keep its numbers on paper, not turn into an unnumbered one. A
            # list that carries on from the one above it says where it starts.
            self.items = []
            self.ordered = tag == "ol"
            self.list_start = 1
            if self.ordered:
                try:
                    self.list_start = int(dict(attrs).get("start") or 1)
                except (TypeError, ValueError):
                    self.list_start = 1
        elif tag == "table":
            self.table = {"head": [], "rows": [], "row": [], "in_head": False}
        elif tag == "thead" and self.table is not None:
            self.table["in_head"] = True
        elif tag == "tbody" and self.table is not None:
            self.table["in_head"] = False
        elif tag == "tr" and self.table is not None:
            self.table["row"] = []
        elif tag in ("th", "td"):
            self._open("cell")
            self.cell_head = tag == "th"
        elif tag == "strong":
            self.text.append("<b>")
        elif tag == "em":
            self.text.append("<i>")
        elif tag == "div":
            self.group = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("p", "h2", "h3"):
            if self.mode == tag:
                self._emit((tag, "".join(self.text).strip()))
                self.mode = None
        elif tag == "li":
            if self.mode == "li" and self.items is not None:
                self.items.append("".join(self.text).strip())
                self.mode = None
        elif tag in ("ul", "ol"):
            if self.items is not None:
                if self.ordered:
                    self._emit(("ol", self.items, self.list_start))
                else:
                    self._emit(("ul", self.items))
                self.items = None
                self.ordered = False
                self.list_start = 1
        elif tag in ("th", "td"):
            if self.table is not None:
                cell = "".join(self.text).strip()
                if self.cell_head:
                    self.table["head"].append(cell)
                else:
                    self.table["row"].append(cell)
                self.mode = None
        elif tag == "tr":
            if self.table is not None and self.table["row"]:
                self.table["rows"].append(self.table["row"])
                self.table["row"] = []
        elif tag == "table":
            if self.table is not None:
                self._emit(("table", self.table["head"], self.table["rows"]))
                self.table = None
        elif tag == "strong":
            self.text.append("</b>")
        elif tag == "em":
            self.text.append("</i>")
        elif tag == "div":
            if self.group is not None:
                group, self.group = self.group, None
                self.blocks.append(("group", group))


def _table(head: list[str], rows: list[list[str]], width: float) -> Table:
    columns = max([len(head)] + [len(row) for row in rows]) if (head or rows) else 1
    # A wide table gets even columns so a heading such as "Commissionable or net"
    # is not broken in the middle of the word; a narrow one gives its first
    # column the room the labels need.
    if 3 <= columns <= 4:
        weights = [1.7] + [1.0] * (columns - 1)
    else:
        weights = [1.0] * columns
    total = sum(weights)
    widths = [width * weight / total for weight in weights]

    head_style = CELL_HEAD_WIDE if columns >= 6 else CELL_HEAD
    cell_style = CELL_WIDE if columns >= 6 else CELL
    data = []
    if head:
        data.append([Paragraph(cell, head_style) for cell in head])
    for row in rows:
        data.append([Paragraph(cell, cell_style) for cell in row])

    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
    ]
    if head:
        style.append(("LINEBELOW", (0, 0), (-1, 0), 0.6, SOFT))

    table = Table(data, colWidths=widths, repeatRows=1 if head else 0, hAlign="LEFT")
    table.setStyle(TableStyle(style))
    return table


def _flowables(blocks: list[tuple], width: float) -> list:
    story: list = []
    for block in blocks:
        kind = block[0]
        if kind == "h2":
            story.append(Paragraph(block[1], H2))
        elif kind == "h3":
            story.append(Paragraph(block[1], H3))
        elif kind == "p":
            story.append(Paragraph(block[1], BODY))
        elif kind == "ul":
            for item in block[1]:
                story.append(Paragraph(item, BULLET, bulletText="•"))
            story.append(Spacer(1, 3))
        elif kind == "ol":
            first = block[2] if len(block) > 2 else 1
            for number, item in enumerate(block[1], start=first):
                story.append(Paragraph(item, BULLET, bulletText=f"{number}."))
            story.append(Spacer(1, 3))
        elif kind == "table":
            story.append(_table(block[1], block[2], width))
            story.append(Spacer(1, 5))
        elif kind == "group":
            story.append(KeepTogether(_flowables(block[1], width)))
    return story


def _sheet(canvas, doc, stamp: bool = True) -> None:
    """The brand, the draft stamp and the address line, as the page prints them."""
    width, height = A4
    left = MARGIN
    right = width - MARGIN
    top = height - 13 * mm
    canvas.saveState()

    canvas.setFont(FONT_BOLD, 14.5)
    canvas.setFillColor(INK)
    canvas.drawString(left, top, "Xpress")
    canvas.setFillColor(ACCENT)
    canvas.drawString(left + canvas.stringWidth("Xpress", FONT_BOLD, 14.5), top, "Tours")

    canvas.setFont(FONT, 5.4)
    canvas.setFillColor(SOFT)
    canvas.drawString(left, top - 6.4 * mm, "N A I R O B I ,  K E N Y A")

    if not stamp:
        # An invoice issued by the office is not a draft: no stamp, just the rule.
        canvas.setStrokeColor(ACCENT)
        canvas.setLineWidth(1.6)
        canvas.line(left, top - 9.6 * mm, right, top - 9.6 * mm)
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(left, 13 * mm, right, 13 * mm)
        canvas.setFont(FONT, 6.2)
        canvas.setFillColor(SOFT)
        canvas.drawString(left, 9.6 * mm, ADDRESS)
        canvas.drawRightString(right, 9.6 * mm, "XpressTours · Nairobi")
        canvas.restoreState()
        return

    stamp = "DRAFT"
    canvas.setFont(FONT_BOLD, 6.8)
    stamp_width = canvas.stringWidth(stamp, FONT_BOLD, 6.8) + 10
    box_top = top + 4
    canvas.setStrokeColor(WARN)
    canvas.setLineWidth(0.9)
    canvas.rect(right - stamp_width, box_top - 13, stamp_width, 13, stroke=1, fill=0)
    canvas.setFillColor(WARN)
    canvas.drawString(right - stamp_width + 5, box_top - 9.4, stamp)
    canvas.setFont(FONT, 5.2)
    canvas.setFillColor(SOFT)
    canvas.drawRightString(right - 0.5, box_top - 17, "not signed")

    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(1.6)
    canvas.line(left, top - 9.6 * mm, right, top - 9.6 * mm)

    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(left, 13 * mm, right, 13 * mm)
    canvas.setFont(FONT, 6.2)
    canvas.setFillColor(SOFT)
    canvas.drawString(left, 9.6 * mm, ADDRESS)
    canvas.drawRightString(right, 9.6 * mm, "XpressTours · Nairobi")
    canvas.restoreState()


def pack_pdf(docs: list[dict], title: str, stamp: bool = True) -> bytes:
    """The documents of a pack as one PDF, each starting on a new sheet."""
    buffer = BytesIO()
    width = A4[0] - 2 * MARGIN
    frame = Frame(
        MARGIN,
        FOOTER_ROOM,
        width,
        A4[1] - TOP_OF_TEXT - FOOTER_ROOM,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="body",
    )
    document = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=TOP_OF_TEXT,
        bottomMargin=FOOTER_ROOM,
        title=title,
        author="XpressTours",
        subject="XpressTours — documents ready to sign",
        creator="XpressTours",
    )
    document.addPageTemplates(
        [
            PageTemplate(
                id="sheet",
                frames=[frame],
                onPage=lambda canvas, doc: _sheet(canvas, doc, stamp=stamp),
            )
        ]
    )

    story: list = []
    for index, item in enumerate(docs):
        if index:
            story.append(PageBreak())
        doc = item["doc"]
        reader = _Blocks()
        reader.feed(item["body"])
        reader.close()
        story.append(Paragraph(doc["title"], TITLE))
        story.append(Paragraph(doc["kind"].upper(), KIND))
        story.extend(_flowables(reader.blocks, width))

    document.build(story)
    return buffer.getvalue()
