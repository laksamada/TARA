"""Build the printable Tara v3 guides with docs/requirements.txt and installed portal dependencies."""

import re
from html import escape
from io import BytesIO
from pathlib import Path

from fontTools.pens.reportLabPen import ReportLabPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from pypdf import PdfReader
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics, ttfonts
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, Table

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUTPUT = ROOT / "output/pdf"
UI = ROOT / "portal/src/ticket.svg"
FONTS = ROOT / "portal/node_modules/@fontsource/fira-sans/files"
DOCUMENTS = {
    "User_Guide": "Panduan pengguna",
    "Testing_Evaluation_Report": "Laporan pengujian dan evaluasi",
    "Arsitektur_Tara": "Arsitektur dan integrasi",
}
W, H = A4
MARGIN = 42
WIDTH = W - 2 * MARGIN
TOP, BOTTOM = H - 76, 62
INK, MUTED, ACCENT = "#212633", "#475569", "#214ED7"
RULE, PALE, GREEN = "#C8CED8", "#ECF1FF", "#136443"
LINK = re.compile(r"\[([^\]]+)\]\((https://[^)]+)\)")
FIGURE = re.compile(r"!\[([^\]]+)\]\(\.\./output/pdf/assets/([-\w]+)\.png\)")
SIDE_WIDTH = {"undangan": 230, "bukti": 244, "uji": 257, "penyebab": 255}
COLUMNS = {
    "Informasi": [24, 76],
    "Contoh": [30, 37, 33],
    "Kendala": [26, 31, 43],
    "Rangkaian": [27, 19, 54],
    "Pemicu awal": [31, 15, 27, 27],
    "Perubahan yang disengaja": [49, 51],
    "Kode": [9, 17, 36, 19, 19],
    "Uji": [9, 34, 27, 30],
    "Kasus": [12, 29, 30, 29],
    "Masalah": [13, 28, 25, 34],
    "Prioritas": [18, 48, 34],
    "Kondisi": [25, 37, 38],
    "Komponen": [23, 35, 42],
    "Berkas": [24, 35, 41],
    "Langkah": [22, 37, 41],
    "Bukti": [23, 39, 38],
    "Perintah": [25, 33, 42],
}


def ticket_icon():
    source = UI.read_text(encoding="utf-8")
    pen = ReportLabPen(None)
    parse_path(re.search(r' d="([^"]+)"', source)[1], pen)
    pen.path.fillColor = colors.HexColor(ACCENT)
    pen.path.strokeColor = None
    drawing = Drawing(28, 28)
    drawing.translate(14, 14)
    drawing.rotate(12)
    drawing.scale(.87, -.87)
    drawing.translate(-16, -16)
    drawing.add(pen.path)
    return drawing


def load_fonts():
    for name, weight in [("Fira", 400), ("FiraMedium", 500), ("FiraBold", 600), ("FiraTitle", 700)]:
        font = TTFont(FONTS / f"fira-sans-latin-{weight}-normal.woff", recalcTimestamp=False)
        font.flavor = None
        buffer = BytesIO()
        font.save(buffer)
        buffer.seek(0)
        pdfmetrics.registerFont(ttfonts.TTFont(name, buffer))
    pdfmetrics.registerFontFamily("Fira", normal="Fira", bold="FiraBold")


def paragraph(text, size, font="Fira", color=INK, leading=1.34, align=0, **opts):
    def emphasize(match):
        label = match[1]
        if len(label) <= 22:
            label = label.replace(" ", "&#160;")
        return f"<b>{label}</b>"

    markup = re.sub(r"\*\*(.+?)\*\*", emphasize, escape(text, quote=False))
    markup = LINK.sub(rf'<a href="\2" color="{ACCENT}"><u>\1</u></a>', markup)
    if markup.startswith("Lulus."):
        markup = markup.replace("Lulus.", f'<font name="FiraBold" color="{GREEN}">Lulus.</font>', 1)
    style = ParagraphStyle("body", fontName=font, fontSize=size, leading=leading * size,
                           alignment=align, textColor=colors.HexColor(color), **opts)
    return Paragraph(markup, style)


def pair(left, right, width, gap=20, align="MIDDLE"):
    return Table([[left, "", right]], [WIDTH - width - gap, gap, width], style=[
        ("VALIGN", (0, 0), (-1, -1), align),
        *[(side + "PADDING", (0, 0), (-1, -1), 0) for side in ("TOP", "BOTTOM", "LEFT", "RIGHT")],
    ])


class Screenshot(Flowable):
    def __init__(self, name, width):
        super().__init__()
        self.path = str(OUTPUT / "assets" / f"{name}.png")
        w, h = ImageReader(self.path).getSize()
        self.width, self.height = width, width * h / w

    def draw(self):
        c = self.canv
        c.drawImage(self.path, 0, 0, self.width, self.height)
        c.setStrokeColor(RULE)
        c.setLineWidth(.55)
        c.rect(0, 0, self.width, self.height, fill=0)


def figure(match, width):
    caption, name = match.groups()
    return [Screenshot(name, width), paragraph(caption, 9.6, color=MUTED, spaceBefore=6)]


class DecisionFlow(Flowable):
    """The Markdown list remains readable without a diagram renderer."""

    def __init__(self, source, branch):
        super().__init__()
        self.nodes = re.findall(r"^- \*\*(.+?)\*\* (.+)$", source, re.M)
        if len(self.nodes) != 6:
            raise ValueError("Expected six diagram nodes")
        self.branch = branch
        self.width, self.height = WIDTH, 196

    def draw(self):
        c = self.canv
        gap, h = 24, 80
        w = (WIDTH - 2 * gap) / 3
        x = [i * (w + gap) for i in range(3)]
        centers = [p + w / 2 for p in x]
        c.setLineWidth(1.15)
        c.setStrokeColor(MUTED)
        for p in x[1:]:
            c.line(p - gap, 156, p - 3, 156)
            c.line(p - 7, 160, p - 3, 156)
            c.line(p - 7, 152, p - 3, 156)
        c.line(centers[2], 116, centers[2], 98)
        if self.branch:
            c.line(centers[0], 98, centers[2], 98)
        else:
            for p in x[1:]:
                c.line(p, 40, p - gap + 3, 40)
                c.line(p - gap + 7, 44, p - gap + 3, 40)
                c.line(p - gap + 7, 36, p - gap + 3, 40)
        for center in centers if self.branch else centers[-1:]:
            c.line(center, 98, center, h + 3)
            c.line(center - 4, h + 7, center, h + 3)
            c.line(center + 4, h + 7, center, h + 3)
        for i, (title, detail) in enumerate(self.nodes):
            first = i < 3
            pos = x[i % 3 if first or self.branch else 5 - i]
            base = 116 if first else 0
            c.setFillColor(PALE if first else "#F4F6F8")
            c.rect(pos, base, w, h, stroke=0, fill=1)
            c.setFillColor(ACCENT if first else INK)
            c.rect(pos, base + h - 2, w, 2, stroke=0, fill=1)
            c.setFont("FiraBold", 11.9)
            text = title if self.branch else f"{i + 1}. {title}"
            if pdfmetrics.stringWidth(text, "FiraBold", 11.9) > w - 8:
                raise ValueError(text)
            c.drawCentredString(pos + w / 2, base + h - 19, text)
            p = paragraph(detail, 10.2, align=1, leading=1.22)
            _, ph = p.wrap(w - 14, h)
            if ph > h - 25:
                raise ValueError(detail)
            p.drawOn(c, pos + 7, base + h - 25 - ph)


def data_table(source, size, pad):
    rows = [[v.strip() for v in row.strip("|").split("|")] for row in source.splitlines()]
    del rows[1]
    name = rows[0][0]
    split = COLUMNS[name]
    widths = [WIDTH * n / 100 for n in split]
    table = []
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), PALE),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, ACCENT),
        ("LINEBELOW", (0, 0), (-1, -1), .45, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), pad),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]
    for i, row in enumerate(rows):
        if len(row) != len(split):
            raise ValueError(row)
        cells = []
        for j, value in enumerate(row):
            centered = name in ("Kode", "Uji", "Kasus") and j == 0
            font = "FiraBold" if not i else "FiraMedium" if not j or (name == "Kode" and j == 4) else "Fira"
            color = ACCENT if not i or centered else INK
            cell = paragraph(value, size, font, color, leading=1.24, align=int(centered))
            if cell.minWidth() > widths[j] - 13:
                raise ValueError(f"Table cell too narrow for {value}")
            cells.append(cell)
        table.append(cells)
    return Table(table, widths, style=style)


def content(source, scale, site):
    body = 11.6 * scale
    small = 10.6 * scale
    gap = 11 * scale
    parts = []
    blocks = re.split(r"\n\s*\n", source.strip())
    consume_next = False
    for index, block in enumerate(blocks):
        if consume_next:
            consume_next = False
            continue
        if block.startswith("# "):
            parts.append((0, paragraph(block[2:], 27.5, "FiraTitle", leading=1.15)))
        elif block.startswith("## "):
            parts.append((gap * 1.48, paragraph(block[3:], 15.5 * scale, "FiraBold", ACCENT, leading=1.15)))
        elif block in ("<!-- diagram -->", "<!-- chain -->"):
            parts.append((gap * 1.5, DecisionFlow(blocks[index + 1], block == "<!-- diagram -->")))
            consume_next = True
        elif block.startswith("|"):
            parts.append((gap, data_table(block, small, 5.5 * scale)))
        elif block.startswith("> "):
            note = paragraph(block[2:], small, "Fira", INK, leading=1.32)
            parts.append((gap * 1.3, Table([[note]], [WIDTH], style=[
                ("LINEBEFORE", (0, 0), (0, 0), 2.4, ACCENT),
                ("BACKGROUND", (0, 0), (0, 0), PALE),
                ("TOPPADDING", (0, 0), (0, 0), 8),
                ("BOTTOMPADDING", (0, 0), (0, 0), 8),
                ("LEFTPADDING", (0, 0), (0, 0), 12),
                ("RIGHTPADDING", (0, 0), (0, 0), 12),
            ])))
        elif re.match(r"^(-|\d+\.) ", block):
            items = []
            for line in block.splitlines():
                mark, value = line.split(" ", 1)
                items.append(paragraph(value, body, leftIndent=18, bulletText="•" if mark == "-" else mark,
                                       bulletColor=colors.HexColor(ACCENT), bulletFontName="FiraBold",
                                       bulletFontSize=body, spaceAfter=7 * scale))
            next_image = FIGURE.fullmatch(blocks[index + 1]) if index + 1 < len(blocks) else None
            if next_image and next_image[2] in SIDE_WIDTH:
                width = SIDE_WIDTH[next_image[2]]
                parts.append((gap, pair(items, figure(next_image, width), width)))
                consume_next = True
            elif site in block:
                qr = Drawing(82, 82)
                qr.add(QrCodeWidget(site, barWidth=82, barHeight=82))
                button = paragraph(f"[Buka Tara]({site})", 10, "FiraBold", ACCENT, align=1)
                parts.append((gap, pair(items, [qr, button], 82)))
            else:
                parts.extend((gap if not i else gap * .65, item) for i, item in enumerate(items))
        elif match := FIGURE.fullmatch(block):
            other = FIGURE.fullmatch(blocks[index + 1]) if index + 1 < len(blocks) else None
            if other:
                width = (WIDTH - 16) / 2
                parts.append((gap, pair(figure(match, width), figure(other, width), width, 16, "TOP")))
                consume_next = True
            else:
                width = {"uji": 350, "penyebab": 320, "kotak": 430, "kampanye": 418,
                         "sumber": 418}.get(match[2], WIDTH)
                parts.append((gap, Screenshot(match[2], width)))
                parts.append((5, paragraph(match[1], 9.6, color=MUTED, align=1)))
        else:
            parts.append((gap * .8, paragraph(block, body)))
    return parts


def print_page(c, source, label, number, count, site):
    title = source.strip().splitlines()[0][2:]
    c.bookmarkPage(str(number))
    c.addOutlineEntry(title, str(number))
    ticket_icon().drawOn(c, MARGIN - 1, H - 52)
    c.setFillColor(INK)
    c.setFont("FiraTitle", 19)
    c.drawString(MARGIN + 30, H - 45, "Tara")
    c.setFillColor(MUTED)
    c.setFont("FiraMedium", 10)
    c.drawString(MARGIN + 77, H - 43, "IT Ticket Resolution Engine")
    c.setFont("FiraMedium", 10.5)
    c.setFillColor(MUTED)
    c.drawRightString(W - MARGIN, H - 42, label)
    c.setStrokeColor(RULE)
    c.setLineWidth(.7)
    for y in (H - 62, 46):
        c.line(MARGIN, y, W - MARGIN, y)
    host = site.removeprefix("https://")
    c.setFont("Fira", 9.5)
    c.drawString(MARGIN, 28, host)
    c.linkURL(site, (MARGIN, 25, MARGIN + pdfmetrics.stringWidth(host, "Fira", 9.5), 38), relative=0)
    c.setFillColor(ACCENT)
    c.setFont("FiraBold", 10)
    c.drawRightString(W - MARGIN, 28, f"{number} / {count}")
    c.setFont("Fira", 9.5)
    c.setFillColor(MUTED)
    c.drawRightString(W - MARGIN - 51, 28, "Tara v3")
    for scale in (1.04, 1, .97, .94, .91, .88):
        layout = content(source, scale, site)
        sizes = [obj.wrapOn(c, WIDTH, H) for _, obj in layout]
        spare = TOP - BOTTOM - sum(h for _, h in sizes) - sum(gap for gap, _ in layout)
        if spare >= 0:
            break
    else:
        raise ValueError(f"{title} overflows by {-spare:.1f} pt. Shorten the text or add a page break.")
    extra = min(spare / (len(layout) - 1), 6)
    y = TOP
    for (gap, obj), (width, height) in zip(layout, sizes):
        y -= gap + height + (extra if gap else 0)
        obj.drawOn(c, MARGIN + (WIDTH - width) / 2, y)
    print(f"{number}/{count}  {title}  scale {scale:.2f}, bottom {y:.0f} pt")
    c.showPage()


def verify(pdf, pages, site):
    reader = PdfReader(pdf)
    if len(reader.pages) != len(pages) or len(reader.outline) != len(pages):
        raise ValueError("Page count or bookmarks changed")
    for number, (source, page) in enumerate(zip(pages, reader.pages), 1):
        links = {a.get_object()["/A"]["/URI"] for a in page["/Annots"]}
        if links != {site, *[m[1] for m in LINK.findall(source)]}:
            raise ValueError(f"Check links on page {number}")
        text = re.sub(r"\s+", "", page.extract_text())
        visible = LINK.sub(r"\1", FIGURE.sub(r"\1", source)).replace("**", "")
        for line in visible.splitlines():
            if line.startswith("<!--") or re.match(r"^\|[- |]+$", line):
                continue
            for cell in re.sub(r"^(#{1,2}|>|-|\d+\.) ", "", line).split("|"):
                if re.sub(r"\s+", "", cell) not in text:
                    raise ValueError(f"Missing text on page {number}: {cell}")


def build(stem, label, site):
    source = (DOCS / f"{stem}.md").read_text(encoding="utf-8")
    pages = source.split("<!-- page -->")
    pdf = BytesIO()
    c = Canvas(pdf, pagesize=A4, pageCompression=1, lang="id-ID", initialFontName="Fira")
    c.setTitle(f"Tara v3 | {label}")
    c.setSubject(pages[0].strip().splitlines()[0][2:])
    c.setAuthor("Mochamad Fachri Alfaridzi")
    c.setCreator("Tara")
    for number, page in enumerate(pages, 1):
        print_page(c, page, label, number, len(pages), site)
    c.save()
    verify(pdf, pages, site)
    (OUTPUT / f"{stem}.pdf").write_bytes(pdf.getvalue())


if __name__ == "__main__":
    load_fonts()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    site = LINK.search((DOCS / "User_Guide.md").read_text(encoding="utf-8"))[2]
    for stem, label in DOCUMENTS.items():
        build(stem, label, site)
