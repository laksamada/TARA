"""Run python scripts/handouts.py after installing docs/requirements.txt and the web dependencies."""

import re
from html import escape
from io import BytesIO
from pathlib import Path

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
PUBLIC = ROOT / "web/public"
FONTS = ROOT / "web/node_modules/@fontsource/fira-sans/files"
DOCUMENTS = {
    "User_Guide": "Panduan pengguna",
    "Testing_Evaluation_Report": "Laporan pengujian dan evaluasi",
    "Arsitektur_Tara": "Arsitektur dan integrasi",
}
W, H = A4
MARGIN = 42
WIDTH = W - 2 * MARGIN
TOP, BOTTOM = H - 76, 62
INK, MUTED, BLUE = "#1E293B", "#475569", "#1D4ED8"
RULE, PALE, GREEN = "#CBD5E1", "#EFF4FF", "#166534"
LINK = re.compile(r"\[([^\]]+)\]\((https://[^)]+)\)")
FIGURE = re.compile(r"!\[([^\]]+)\]\(assets/([-\w]+)\.png\)")

# Rectangles in the original 1.25x browser captures, in top-left pixel coordinates.
CROPS = {
    "campaign": (156, 0, 1644, 943),
    "complaint": (590, 304, 1210, 821),
    "verified": (188, 343, 1064, 625),
    "question": (188, 343, 1064, 850),
    "staff": (1090, 343, 1612, 1051),
    "queue": (187, 363, 1613, 1151),
}
SIDE_WIDTH = {"complaint": 247, "staff": 219}
COLUMNS = {
    "Status": [27, 73],
    "Profil dan halaman": [32, 68],
    "Kendala": [32, 68],
    "Bagian": [26, 74],
    "Data": [23, 77],
    "Situs": [23, 77],
    "Sampel": [26, 21, 24, 29],
    "ID dan ringkasan": [34, 31, 35],
    "Ukuran": [46, 18, 18, 18],
    "Prioritas": [16, 84],
}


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
    markup = LINK.sub(rf'<a href="\2" color="{BLUE}"><u>\1</u></a>', markup)
    if markup.startswith("Lulus."):
        markup = markup.replace("Lulus.", f'<font name="FiraBold" color="{GREEN}">Lulus.</font>', 1)
    style = ParagraphStyle("body", fontName=font, fontSize=size, leading=leading * size,
                           alignment=align, textColor=colors.HexColor(color), **opts)
    return Paragraph(markup, style)


def pair(left, right, width, gap=20):
    return Table([[left, "", right]], [WIDTH - width - gap, gap, width], style=[
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        *[(side + "PADDING", (0, 0), (-1, -1), 0) for side in ("TOP", "BOTTOM", "LEFT", "RIGHT")],
    ])


class Screenshot(Flowable):
    def __init__(self, name, width):
        super().__init__()
        self.path = str(DOCS / "assets" / f"{name}.png")
        self.crop = CROPS[name]
        left, top, right, bottom = self.crop
        self.width = width
        self.scale = width / (right - left)
        self.height = (bottom - top) * self.scale

    def draw(self):
        c = self.canv
        left, _, right, bottom = self.crop
        w, h = ImageReader(self.path).getSize()
        if right > w or bottom > h:
            raise ValueError(f"Update the crop for {self.path} ({w} x {h})")
        c.saveState()
        path = c.beginPath()
        path.rect(0, 0, self.width, self.height)
        c.clipPath(path, stroke=0)
        c.drawImage(self.path, -left * self.scale, (bottom - h) * self.scale, w * self.scale, h * self.scale)
        c.restoreState()
        c.setStrokeColor(RULE)
        c.setLineWidth(.55)
        c.rect(0, 0, self.width, self.height, fill=0)


class DecisionFlow(Flowable):
    def __init__(self):
        super().__init__()
        self.width, self.height = WIDTH, 177

    def draw(self):
        c = self.canv
        gap = 26
        w = (WIDTH - 2 * gap) / 3
        x = [i * (w + gap) for i in range(3)]
        centers = [p + w / 2 for p in x]
        c.setLineWidth(1.2)
        c.setStrokeColor(MUTED)
        c.setFillColor(MUTED)
        for p in x[1:]:
            c.line(p - gap, 147, p - 3, 147)
            c.line(p - 7, 151, p - 3, 147)
            c.line(p - 7, 143, p - 3, 147)
        c.line(centers[2], 117, centers[2], 97)
        c.line(centers[0], 97, centers[2], 97)
        for center in centers:
            c.line(center, 97, center, 78)
            c.line(center - 4, 82, center, 78)
            c.line(center + 4, 82, center, 78)
        for i, (title, detail) in enumerate([
            ("Terima laporan", "Simpan tiket, sesi dan konteks halaman."),
            ("Periksa gejala", "Baca bukti yang diizinkan. Tanyakan sekali bila perlu."),
            ("Tentukan langkah", "Server memeriksa bukti, sasaran dan izin."),
            ("Pemulihan", "Jalankan prosedur yang diizinkan. Tutup hanya jika hasilnya terverifikasi."),
            ("IT Support", "Izin tidak cukup, hasil belum benar atau penyebab belum jelas."),
            ("Pengembang", "Bukti menunjukkan cacat kode dan pemilik layanan sudah diketahui."),
        ]):
            first = i < 3
            pos = x[i % 3]
            base, height = (117, 60) if first else (0, 75)
            c.setFillColor(PALE if first else "#F8FAFC")
            c.rect(pos, base, w, height, stroke=0, fill=1)
            c.setFillColor(BLUE if first else INK)
            c.rect(pos, base + height - 2, w, 2, stroke=0, fill=1)
            c.setFont("FiraBold", 12)
            c.drawCentredString(pos + w / 2, base + height - 19, title)
            p = paragraph(detail, 10.2, align=1, leading=1.22)
            _, ph = p.wrap(w - 14, height)
            if ph > height - 24:
                raise ValueError(detail)
            p.drawOn(c, pos + 7, base + height - 25 - ph)


def data_table(source, size, pad):
    rows = [[v.strip() for v in row.strip("|").split("|")] for row in source.splitlines()]
    del rows[1]
    name = rows[0][0]
    split = COLUMNS.get(name, [24, 76])
    if name == "ID":
        split = [8, 31, 30, 31] if len(rows[0]) == 4 else [8, 40, 52]
    widths = [WIDTH * n / 100 for n in split]
    table = []
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), PALE),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, BLUE),
        ("LINEBELOW", (0, 0), (-1, -1), .45, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), pad),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]
    for i, row in enumerate(rows):
        if len(row) != len(split):
            raise ValueError(row)
        if row[0] in ("B01", "D01"):
            style.append(("LINEABOVE", (0, i), (-1, i), 1, MUTED))
        cells = []
        for j, value in enumerate(row):
            centered = name in ("Sampel", "Ukuran") and j > 0
            font = "FiraBold" if not i else "FiraMedium" if not j or centered else "Fira"
            color = BLUE if not i or (name == "ID" and not j) else INK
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
    for index, block in enumerate(blocks):
        if block.startswith("# "):
            parts.append((0, paragraph(block[2:], 27.5, "FiraTitle", leading=1.15)))
        elif block.startswith("## "):
            parts.append((gap * 1.48, paragraph(block[3:], 15.5 * scale, "FiraBold", BLUE, leading=1.15)))
        elif block == "<!-- diagram -->":
            parts.append((gap * 1.5, DecisionFlow()))
        elif block.startswith("|"):
            parts.append((gap, data_table(block, small, 5.5 * scale)))
        elif block.startswith("> "):
            note = paragraph(block[2:], small, "Fira", INK, leading=1.32)
            parts.append((gap * 1.3, Table([[note]], [WIDTH], style=[
                ("LINEBEFORE", (0, 0), (0, 0), 2.4, BLUE),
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
                                       bulletColor=colors.HexColor(BLUE), bulletFontName="FiraBold",
                                       bulletFontSize=body, spaceAfter=7 * scale))
            next_image = FIGURE.fullmatch(blocks[index + 1]) if index + 1 < len(blocks) else None
            if next_image and next_image[2] in SIDE_WIDTH:
                caption, name = next_image.groups()
                width = SIDE_WIDTH[name]
                fig = [Screenshot(name, width), paragraph(caption, 9.3, color=MUTED, spaceBefore=6)]
                parts.append((gap, pair(items, fig, width)))
            elif site in block:
                qr = Drawing(82, 82)
                qr.add(QrCodeWidget(site, barWidth=82, barHeight=82))
                button = paragraph(f"[Buka demo]({site})", 10, "FiraBold", BLUE, align=1)
                parts.append((gap, pair(items, [qr, button], 82)))
            else:
                parts.extend((gap if not i else gap * .65, item) for i, item in enumerate(items))
        elif match := FIGURE.fullmatch(block):
            caption, name = match.groups()
            if name not in SIDE_WIDTH:
                width = min(WIDTH, {"verified": 456, "question": 352, "queue": 540}.get(name, WIDTH) * scale)
                parts.append((gap, Screenshot(name, width)))
                parts.append((5, paragraph(caption, 9.4, color=MUTED, align=1)))
        else:
            parts.append((gap * .8, paragraph(block, body)))
    return parts


def print_page(c, source, label, number, count, site):
    title = source.strip().splitlines()[0][2:]
    c.bookmarkPage(str(number))
    c.addOutlineEntry(title, str(number))
    c.drawImage(str(PUBLIC / "tara.png"), MARGIN - 1, H - 54, 32, 32, mask="auto", preserveAspectRatio=True)
    c.setFillColor(INK)
    c.setFont("FiraTitle", 18)
    c.drawString(MARGIN + 37, H - 44, "Tara")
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
    c.setFillColor(BLUE)
    c.setFont("FiraBold", 10)
    c.drawRightString(W - MARGIN, 28, f"{number} / {count}")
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
    c.setTitle(f"Tara | {label}")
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
