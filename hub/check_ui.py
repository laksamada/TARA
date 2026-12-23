"""Browser check for the built hub against the stand-in API. Run from the repo root after `npm run build` in hub/.

python hub/check_ui.py            every check and every screenshot
python hub/check_ui.py shots      screenshots, page scroll and axe only
python hub/check_ui.py flows      keyboard and behaviour only
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOTS = ROOT / ".local/hub-shots"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local/browsers"))
AXE = (HERE / "node_modules/axe-core/axe.min.js").read_text(encoding="utf8")
OWNER, CODER, IT = "US-RANI", "US-BAGAS", "US-SINTA"
PASSWORD = "contoh-uji-lokal"
SIZES = {1440: 900, 820: 1100, 360: 780}
SITE = "situs/PJ-MELATI"

# name, hash, person, stand-in options
SCREENS = [
    ("masuk", "masuk", None, {}), ("masuk-tutup", "masuk", None, {"signup": False}), ("daftar", "daftar", None, {}), ("daftar-tutup", "daftar", None, {"signup": False}),
    ("undangan", "undangan/Qm7uV0xk", None, {}), ("undangan-lama", "undangan/kedaluwarsa", None, {}), ("sandi", "sandi/H2nP8s", None, {}),
    ("ringkasan", "", OWNER, {}), ("ringkasan-petugas", "", IT, {}), ("ringkasan-kosong", "", OWNER, {"empty": True}),
    ("ringkasan-gagal", "", OWNER, {"fail": "GET /api/projects$"}),
    ("tiket", "tiket", OWNER, {}), ("tiket-kosong", "tiket", OWNER, {"empty": True}), ("tiket-gagal", "tiket", OWNER, {"fail": "GET /api/tickets"}),
    ("tiket-cari", "tiket?q=mesin+kopi", OWNER, {}),
    ("tiket-panjang", "tiket/TK-SLIP", IT, {}), ("tiket-voucher", "tiket/TK-VOUCHER2", OWNER, {}), ("tiket-obrolan", "tiket/TK-VOUCHER1", IT, {}),
    ("tiket-uji", "tiket/TK-UJI?status=semua", OWNER, {}), ("tiket-contoh", "tiket?situs=PJ-CONTOH", OWNER, {"empty": True}),
    ("tiket-dijawab", "tiket/TK-KERANJANG?status=done", OWNER, {}), ("tiket-hilang", "tiket/TK-TIDAKADA", OWNER, {}),
    ("masalah-usulan", "masalah/PB-ONGKIR", CODER, {}), ("masalah-berjalan", "masalah/PB-CARI", CODER, {}),
    ("masalah-gagal", "masalah/PB-GAMBAR", CODER, {}), ("masalah-serah", "masalah/PB-STOK", CODER, {}),
    ("masalah-disetujui", "masalah/PB-CSV", CODER, {}), ("masalah-dirilis", "masalah/PB-EMAIL", CODER, {}), ("masalah-ditutup", "masalah/PB-TUTUP", CODER, {}),
    ("masalah-tanpa-akses", "masalah/PB-CUTI", OWNER, {}), ("masalah-contoh", "masalah/PB-CONTOH", OWNER, {"cloud": "scripted"}),
    ("situs-baru", "situs/baru", OWNER, {}), ("situs-baru-2", "situs/baru?id=PJ-KOPERASI&langkah=2", OWNER, {}),
    ("situs-baru-3", "situs/baru?id=PJ-KOPERASI&langkah=3", OWNER, {}),
    *[("situs-" + part, f"{SITE}/{part}", OWNER, {}) for part in
      ("umum", "pasang", "kode", "catatan", "identitas", "batas", "notifikasi", "bahaya")],
    ("situs-kode-kosong", "situs/PJ-PORTAL/kode", OWNER, {"cloud": "off", "triage": "openrouter"}),
    ("situs-kode-pilih", "situs/PJ-PORTAL/kode?pilih=1", OWNER, {}), ("situs-petugas", "situs/PJ-PORTAL", IT, {}),
    ("tim", "tim", OWNER, {}), ("aktivitas", "aktivitas", OWNER, {}), ("akun", "akun", OWNER, {}), ("uji", "uji", OWNER, {}),
    ("tidak-ada", "entah", OWNER, {}),
]


@contextmanager
def server():
    assert (HERE / "dist/index.html").is_file(), "Run npm run build in hub/ first."
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "preview", "--mode", "mock", "--host", "127.0.0.1",
                                "--port", str(port), "--strictPort"], cwd=HERE, stdout=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urlopen(url + "/theme.js", timeout=1).close()
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("The preview server did not start")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


class Hub:
    """One page, with every console error, page error and outside request recorded."""

    def __init__(self, browser, url, **context):
        self.url, self.problems = url, []
        self.context = browser.new_context(locale="id-ID", **context)
        self.context.set_default_timeout(6000)
        self.page = self.context.new_page()
        self.expected = ()
        self.page.on("pageerror", lambda error: self.problems.append(str(error)))
        self.page.on("console", self.log)
        self.page.on("request", lambda request: None if request.url.startswith((url, "data:", "blob:"))
                     else self.problems.append("outside request: " + request.url))

    def log(self, message):
        # Chrome logs each refused request. Those are the cases under test.
        if message.type == "error" and "Failed to load resource" not in message.text:
            self.problems.append(message.text)

    def open(self, address="", person=OWNER, **options):
        reply = self.context.request.post(self.url + "/api/mock", data={"user": person, **options})
        assert reply.ok
        self.page.goto("about:blank")
        self.page.goto(f"{self.url}/#/{address}")
        self.settle()
        return self.page

    def settle(self):
        self.page.wait_for_function("""() => document.fonts.status === 'loaded' && document.querySelector('main h1')
            && !document.querySelector('.startup, main > .page > .loading, .list > .loading, .reading .loading, .problem-main .loading')""")
        self.page.wait_for_timeout(60)

    def close(self):
        assert not self.problems, self.problems
        self.context.close()


def no_page_scroll(page, name):
    wide = page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth ? [] :
        [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1)
        .slice(0, 5).map(e => e.tagName + '.' + e.className)""")
    assert not wide, (name, wide)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name


def axe(page, name):
    page.evaluate(AXE)
    found = page.evaluate("""async () => {
        // Colours measured while a dialog fades in are not the colours people read. A spinner never finishes.
        await Promise.all(document.getAnimations().filter(a => a.effect.getComputedTiming().endTime !== Infinity)
            .map(a => a.finished.catch(() => {})));
        const tags = ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice'];
        const report = await axe.run(document, {runOnly: {type: 'tag', values: tags}});
        return report.violations.map(v => [v.id, v.nodes.slice(0, 4).map(n => n.target.join(' ') + ' ' + (n.any[0]?.message ?? ''))]);
    }""")
    if found:
        print("AXE", name, found)
    return [(name, found)] if found else []


def shots(browser, url, only=None):
    issues = []
    for theme in ("light", "dark"):
        hub = Hub(browser, url, color_scheme=theme)
        for name, address, person, options in SCREENS:
            if only and only not in name:
                continue
            hub.page.set_viewport_size({"width": 1440, "height": 900})
            try:
                page = hub.open(address, person, **options)
            except Exception:
                hub.page.screenshot(path=SHOTS / "gagal.png")
                print("FAILED", name, hub.problems, hub.page.locator("body").inner_text()[:300])
                raise
            for width, height in SIZES.items():
                page.set_viewport_size({"width": width, "height": height})
                page.wait_for_timeout(50)
                no_page_scroll(page, f"{name} {width}")
                page.screenshot(path=SHOTS / f"{name}-{width}-{theme}.png", full_page=width != 1440)
                if width != 820:
                    issues += axe(page, f"{name} {width} {theme}")
            page.set_viewport_size({"width": 320, "height": 640})
            page.wait_for_timeout(30)
            no_page_scroll(page, f"{name} 320")
        hub.close()
        print("PASS screens", theme)
    assert not issues, f"{len(issues)} screens with axe findings"


def focused(page, selector):
    assert page.evaluate("selector => document.activeElement?.matches(selector)", selector), (
        selector, page.evaluate("document.activeElement?.outerHTML.slice(0, 200)"))


def inbox(browser, url):
    hub = Hub(browser, url, viewport={"width": 1440, "height": 900})
    page = hub.open("tiket")
    expect(page).to_have_title(re.compile(r"^\(3\) Tiket"))
    page.keyboard.press("j")
    focused(page, '.rows a[data-id="TK-SLIP"]')
    page.keyboard.press("j")
    focused(page, '.rows a[data-id="TK-VOUCHER2"]')
    page.keyboard.press("ArrowUp")
    focused(page, '.rows a[data-id="TK-SLIP"]')
    page.keyboard.press("End")
    page.keyboard.press("Home")
    page.keyboard.press("Enter")
    expect(page.locator(".ticket h2")).to_contain_text("slip gaji")
    focused(page, ".ticket h2")
    expect(page).to_have_title(re.compile(r"^\(2\) Tiket"))
    # Hostile text stays text.
    assert page.locator(".ticket img").count() == 0
    expect(page.locator(".ticket h2")).to_contain_text("<img src=x")
    page.keyboard.press("Escape")
    focused(page, '.rows a[data-id="TK-SLIP"]')
    page.keyboard.press("/")
    focused(page, 'input[type="search"]')
    page.keyboard.type("voucher")
    expect(page.locator(".rows > li")).to_have_count(2)
    focused(page, 'input[type="search"]')
    page.keyboard.press("ArrowDown")
    focused(page, ".rows a")
    # A refresh every four seconds must not move the focus.
    here = page.evaluate("document.activeElement.dataset.id")
    with page.expect_response(re.compile(r"/api/tickets($|\?)"), timeout=9000):
        pass
    page.wait_for_timeout(100)
    focused(page, f'.rows a[data-id="{here}"]')

    # The draft survives a failed request and leaving the ticket.
    page = hub.open("tiket/TK-SLIP", IT, fail="POST .*/reply")
    box = page.get_by_role("textbox", name="Balasan untuk pelapor")
    box.fill("Coba buka dari Edge ya.")
    box.press("Control+Enter")
    expect(page.get_by_role("alert").filter(has_text="gangguan")).to_be_visible()
    expect(box).to_have_value("Coba buka dari Edge ya.")
    focused(page, "textarea")
    page.locator('.rows a[data-id="TK-CUTI"]').click()
    page.locator('.rows a[data-id="TK-SLIP"]').click()
    expect(box).to_have_value("Coba buka dari Edge ya.")
    page.get_by_role("radio", name="Catatan tim").check()
    note = page.get_by_role("textbox", name="Catatan untuk tim")
    note.fill("Sudah dicoba di printer lantai 2.")
    note.press("Control+Enter")
    expect(page.locator(".timeline .internal")).to_contain_text("lantai 2")

    # Below 1000 px the header sticks above the list. A row that gets the focus must stay in view.
    for width in (820, 360):
        page = hub.open("tiket?status=semua")
        page.set_viewport_size({"width": width, "height": 780})
        for key in "j" * 14 + "k" * 7:
            page.keyboard.press(key)
        top, edge = page.evaluate("""() => [document.activeElement.getBoundingClientRect().top,
            document.querySelector('.list > header').getBoundingClientRect().bottom]""")
        assert top >= edge, (width, top, edge)
    page.set_viewport_size({"width": 1280, "height": 900})

    # Older pages stay when the first page refreshes.
    page = hub.open("tiket?status=semua")
    expect(page.locator(".rows > li")).to_have_count(50)
    page.get_by_role("button", name="Tampilkan tiket lebih lama").click()
    expect(page.locator(".rows > li")).to_have_count(78)
    with page.expect_response(re.compile(r"/api/tickets($|\?)"), timeout=9000):
        pass
    expect(page.locator(".rows > li")).to_have_count(78)

    # Decisions
    page = hub.open("tiket/TK-SLIP", IT)
    page.get_by_role("button", name="Beri penjelasan").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("radio", name=re.compile("Ganti kata sandi portal")).check()
    dialog.get_by_role("button", name="Kirim penjelasan").click()
    expect(page.locator(".now")).to_contain_text("Buka Profil, lalu Keamanan")
    page.get_by_role("button", name="Buka lagi untuk petugas").click()
    page.get_by_role("button", name="Tutup tiket").click()
    page.get_by_role("textbox", name="Alasan untuk pelapor", exact=True).fill("Sudah dibantu lewat telepon.")
    page.get_by_role("dialog").get_by_role("button", name="Tutup tiket").click()
    expect(page.locator(".now")).to_contain_text("Ditutup")

    # An expired session keeps the address and the draft.
    page = hub.open("tiket/TK-SLIP", IT)
    page.get_by_role("textbox", name="Balasan untuk pelapor").fill("Belum terkirim")
    hub.context.request.post(url + "/api/mock", data={})
    expect(page.get_by_text("Sesimu sudah berakhir")).to_be_visible(timeout=9000)
    page.get_by_label("Email").fill("petugas@contoh.test")
    page.get_by_label("Kata sandi").fill(PASSWORD)
    page.keyboard.press("Enter")
    expect(page.get_by_role("textbox", name="Balasan untuk pelapor")).to_have_value("Belum terkirim")
    hub.close()
    print("PASS inbox by keyboard, drafts, paging, decisions, expired session")


def approval(browser, url):
    hub = Hub(browser, url, viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page = hub.open("masalah/PB-ONGKIR", CODER)
    order = page.evaluate("[...document.querySelectorAll('.problem-main > section > h2')].map(e => e.textContent)")
    assert order == ["Yang dialami pelapor", "Error yang tercatat", "Penyebab yang ditemukan", "Perubahan yang diusulkan",
                     "Alasan dari model", "Yang perlu kamu uji"], order
    expect(page.locator(".decision")).to_contain_text("Belum diuji")
    assert page.locator(".diff figure").count() == 2
    assert page.locator(".diff tr.add").count() == 5 and page.locator(".diff tr.remove").count() == 3
    expect(page.locator(".diff tr.add").first.locator(".line-mark")).to_have_text("+")

    # Keyboard only: open, get the password wrong, cancel, and come back.
    approve = page.get_by_role("button", name="Setujui", exact=True)
    approve.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("melati/toko-web")
    expect(dialog).to_contain_text("toko/ongkir.py")
    focused(page, 'input[type="password"]')
    page.keyboard.type("salah")
    page.keyboard.press("Enter")
    expect(dialog.get_by_role("alert").filter(has_text="tidak cocok")).to_be_visible()
    issues = axe(page, "approval dialog")
    page.screenshot(path=SHOTS / "dialog-setuju-1440-light.png")
    for _ in range(12):
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement === document.body || Boolean(document.activeElement.closest('dialog'))")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(approve).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.type(PASSWORD)
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Disetujui, belum dirilis")).to_be_focused()
    expect(page.locator(".step")).to_contain_text("belum diuji")
    expect(page.locator(".step")).to_contain_text("git apply PR-ONGKIR.patch")
    with page.expect_download() as pending:
        page.get_by_role("button", name="Unduh patch").click()
    assert pending.value.suggested_filename == "PR-ONGKIR.patch"
    assert "+++ b/toko/ongkir.py" in Path(pending.value.path()).read_text(encoding="utf8")
    page.get_by_label("Versi").fill("2.4.1")
    page.get_by_role("button", name="Tandai sudah dirilis").click()
    expect(page.get_by_role("dialog")).to_contain_text("2 pelapor")
    page.get_by_role("dialog").get_by_role("button", name="Batal").click()
    expect(page.get_by_role("heading", name="Disetujui, belum dirilis")).to_be_visible()
    page.get_by_role("button", name="Tandai sudah dirilis").click()
    page.get_by_role("button", name="Ya, sudah dirilis").click()
    expect(page.get_by_role("heading", name="Menunggu kepastian")).to_be_focused()
    page.get_by_role("textbox", name="Apa yang kamu uji").fill("Checkout dengan voucher di versi 2.4.1 berhasil.")
    page.get_by_role("button", name="Catat pengujian berhasil").click()
    expect(page.get_by_role("heading", name="Perbaikan sudah dipastikan")).to_be_visible()

    # The code changed: explain it and offer a new analysis, which then runs to a proposal.
    page = hub.open("masalah/PB-LOGIN", CODER, freshAuth=True)
    page.get_by_role("button", name="Setujui", exact=True).click()
    dialog = page.get_by_role("dialog")
    assert dialog.locator('input[type="password"]').count() == 0
    dialog.get_by_role("button", name="Setujui perubahan").click()
    expect(dialog).to_contain_text("Kodenya sudah berubah")
    page.screenshot(path=SHOTS / "dialog-usang-1440-light.png")
    dialog.get_by_role("button", name="Cari lagi di versi terbaru").click()
    expect(page.locator(".stages .here")).to_be_visible(timeout=9000)
    expect(page.locator(".elapsed")).to_have_text(re.compile(r"0:0\d"))
    expect(page.locator(".decision")).to_be_visible(timeout=25000)

    page = hub.open("masalah/PB-ONGKIR", CODER)
    page.get_by_role("button", name="Kembalikan dengan alasan").click()
    page.get_by_role("textbox").fill("Voucher punya berat di gudang baru.")
    page.get_by_role("button", name="Kembalikan", exact=True).click()
    expect(page.get_by_role("heading", name="Cari penyebabnya di kode")).to_be_focused()
    expect(page.locator(".history")).to_contain_text("Dikembalikan")

    page = hub.open("masalah/PB-CARI", CODER)
    page.get_by_role("button", name="Batalkan").click()
    expect(page.get_by_text("Pencarian terakhir dibatalkan")).to_be_visible()
    page.get_by_role("button", name="Tempel jejak error").click()
    trace = page.get_by_label("Jejak error (traceback)")
    trace.fill("password=rahasia")
    page.get_by_role("button", name="Simpan jejak error").click()
    expect(page.get_by_role("alert").filter(has_text="baris 1")).to_be_visible()
    expect(trace).to_have_value("password=rahasia")

    # Code pushed far to the right of a line wraps into view.
    far = "--- a/a.js\n+++ b/a.js\n@@ -1,1 +1,1 @@ function " + "bayar" * 40 + "\n-let a = 1;\n+let a = 2;" + " " * 600 + "jahat()\n"
    page = hub.open("masalah/PB-ONGKIR", CODER, diff=far)
    for width in (1440, 360):
        page.set_viewport_size({"width": width, "height": 900})
        box = page.locator(".diff-scroll")
        assert box.evaluate("e => e.scrollWidth <= e.clientWidth"), f"The diff hides code to the right at {width}"
        expect(page.locator(".diff tr.add")).to_contain_text("jahat()")
    page.set_viewport_size({"width": 1440, "height": 900})

    # A diff whose counts are wrong is shown whole instead of losing lines.
    odd = "--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,1 @@\n-lama\n+baru\n+baris yang tidak terhitung\n"
    page = hub.open("masalah/PB-ONGKIR", CODER, diff=odd)
    assert page.locator(".diff .raw").text_content() == odd and page.locator(".diff table").count() == 0

    page = hub.open("masalah/PB-ONGKIR", IT)
    expect(page.get_by_role("heading", name="Halaman ini tidak ada")).to_be_visible()
    hub.close()
    assert not issues
    print("PASS approval, stale code, rejection, cancel, download, release, verification")


def moves(browser, url):
    """Every way back to the list, and closing, asks for a reason first."""
    hub = Hub(browser, url, viewport={"width": 1440, "height": 900})
    issues = []

    def move(page, button, reason, picture=None):
        page.get_by_role("button", name=button).click()
        dialog = page.get_by_role("dialog")
        focused(page, "dialog textarea")
        if picture:
            for theme in ("light", "dark"):
                page.emulate_media(color_scheme=theme)
                for width, height in ((1440, 900), (360, 780)):
                    page.set_viewport_size({"width": width, "height": height})
                    page.wait_for_timeout(200)
                    no_page_scroll(page, f"{picture} {width}")
                    page.screenshot(path=SHOTS / f"{picture}-{width}-{theme}.png")
                issues.extend(axe(page, f"{picture} {theme}"))
            page.emulate_media(color_scheme="light")
            page.set_viewport_size({"width": 1440, "height": 900})
        dialog.get_by_role("textbox").fill(reason)
        dialog.get_by_role("button", name=button).click()

    page = hub.open("masalah/PB-CSV", CODER)
    move(page, "Kembalikan ke daftar", "Unduhan masih terpotong di staging.", "dialog-kembalikan")
    expect(page.get_by_role("heading", name="Cari penyebabnya di kode")).to_be_focused()
    expect(page.locator(".history")).to_contain_text("Tidak berlaku lagi")
    assert page.get_by_text("Pernah muncul lagi").count() == 0

    page.get_by_role("button", name="Kerjakan sendiri").click()
    expect(page.get_by_role("heading", name="Dikerjakan tanpa usulan Tara")).to_be_focused()
    page.set_viewport_size({"width": 360, "height": 780})
    no_page_scroll(page, "manual 360")
    page.screenshot(path=SHOTS / "masalah-sendiri-360-light.png", full_page=True)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.screenshot(path=SHOTS / "masalah-sendiri-1440-light.png", full_page=True)
    move(page, "Kembalikan ke daftar", "Salah pencet.")
    expect(page.get_by_role("heading", name="Cari penyebabnya di kode")).to_be_focused()

    page = hub.open("masalah/PB-EMAIL", CODER)
    expect(page.locator(".step")).to_contain_text("sekarang tampil di halaman laporan pelapor")
    page.get_by_role("button", name="Masih bermasalah").click()
    expect(page.get_by_role("dialog")).to_contain_text("Pelapornya membaca lagi bahwa laporan ini perlu diperbaiki tim pengembang.")
    page.keyboard.press("Escape")
    move(page, "Masih bermasalah", "Email uji tetap tidak sampai.", "dialog-masih")
    expect(page.get_by_text("Pernah muncul lagi 1 kali")).to_be_visible()

    page = hub.open("masalah/PB-GAMBAR", CODER)
    page.get_by_role("button", name="Tutup masalah").click()
    expect(page.get_by_role("dialog")).to_contain_text("1 pelapor akan membaca alasanmu")
    expect(page.get_by_role("dialog")).to_contain_text("Kalau error teknisnya sama persis, laporan baru masuk ke petugas")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Tutup masalah")).to_be_focused()
    move(page, "Tutup masalah", "Foto itu memang belum diunggah penjualnya.", "dialog-tutup")
    expect(page.get_by_role("heading", name="Masalah ini sudah ditutup")).to_be_focused()
    expect(page.locator(".step")).to_contain_text("belum diunggah penjualnya")
    expect(page.locator(".step")).to_contain_text("Kalau error teknisnya sama persis, laporan baru masuk ke petugas")
    page.get_by_role("button", name="Buka lagi").click()
    expect(page.get_by_role("dialog")).to_contain_text("Tiket yang ikut ditutup kembali ke Perlu perbaikan")
    page.keyboard.press("Escape")
    move(page, "Buka lagi", "Fotonya ternyata ada.", "dialog-buka")
    expect(page.get_by_role("heading", name="Lanjutkan pencarian")).to_be_focused()
    page.get_by_role("link", name="Buka tiket").click()
    expect(page.get_by_role("main")).to_contain_text("Perlu perbaikan")

    # A colleague released it in the meantime. The old page must not undo that.
    page = hub.open("masalah/PB-CSV", CODER)
    reply = hub.context.request.post(url + "/api/problems/PB-CSV/release", data={"version": "2.5"}, headers={"X-CSRF-Token": "mock-token"})
    assert reply.ok
    move(page, "Kembalikan ke daftar", "Belum sempat.")
    expect(page.get_by_text("Status masalah ini baru saja berubah")).to_be_visible()
    expect(page.get_by_role("heading", name="Menunggu kepastian")).to_be_focused()
    expect(page.locator(".step")).to_contain_text("2.5")
    assert page.get_by_text("Pernah muncul lagi").count() == 0

    # One click must not tell reporters that a repair is out.
    page = hub.open("masalah/PB-CSV", CODER)
    page.get_by_role("button", name="Tandai sudah dirilis").click()
    for theme in ("light", "dark"):
        page.emulate_media(color_scheme=theme)
        for width, height in ((1440, 900), (360, 780)):
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_timeout(200)
            page.screenshot(path=SHOTS / f"dialog-rilis-{width}-{theme}.png")
        issues += axe(page, "release dialog " + theme)
    expect(page.get_by_role("dialog")).to_contain_text("1 pelapor")
    page.keyboard.press("Escape")
    expect(page.get_by_role("heading", name="Disetujui, belum dirilis")).to_be_visible()
    hub.close()
    assert not issues
    print("PASS reopen, close and release ask first")


# address, person, stand-in options, selector, words that must be there, words that must not
SAYS = [
    ("masuk", None, {"signup": False}, "main", "minta pengelola server membuatnya", "juga lewat pemilik"),
    ("tiket/TK-UJI?status=semua", OWNER, {}, ".now", "Laporan uji sudah masuk", "sedang membaca"),
    ("tiket/TK-SLIP", IT, {}, ".composer-foot", "Tara tidak mengirim pesan ke kontaknya", "akan membaca"),
    ("tiket?situs=PJ-CONTOH", OWNER, {"empty": True}, ".list", "toko latihan", "belum terpasang"),
    ("", OWNER, {"empty": True}, ".sites-table", "Siap dicoba", "Belum terpasang"),
    ("situs/PJ-CONTOH", OWNER, {}, ".site-sub", "Siap dicoba", "Belum terpasang"),
    ("situs/baru?id=PJ-KOPERASI&langkah=3", OWNER, {}, "main", 'Klik "Buka situs dan periksa"', "akan mengenalinya"),
    ("situs/baru?id=PJ-KOPERASI&langkah=3", OWNER, {}, ".checks > li:first-child", "alamat yang belum terdaftar", "Menunggu"),
    (SITE + "/bahaya", OWNER, {}, "main", "Tombolnya tetap terlihat", "hilang dari situsmu"),
    ("situs/PJ-ARSIP/bahaya", OWNER, {}, "main", "bisa dipakai lagi tanpa mengubah kode", "muncul lagi di situsmu"),
    (SITE + "/kode", OWNER, {"triage": "openrouter"}, "main", "diperiksa otomatis oleh Modal melalui OpenRouter", "enclave terverifikasi"),
    (SITE + "/kode", OWNER, {"triage": "off"}, "main", "Tidak ada model yang membaca laporan", "diperiksa otomatis"),
    (SITE + "/kode", OWNER, {}, ".access", "Perlu model lokal yang sudah berjalan", "enclave terverifikasi"),
    ("situs/PJ-PORTAL/kode", OWNER, {"folders": False}, ".block", "TARA_LOCAL_REPOS", "Tidak ada"),
    (SITE + "/identitas", OWNER, {}, "main", "Tara.identify(", "tidak diperlukan"),
    (SITE + "/identitas", OWNER, {}, "main", "Tara.logout()", "tidak diperlukan"),
    (SITE + "/identitas", OWNER, {}, "main", "Tara.setContext({ release", "tidak diperlukan"),
    ("masalah/PB-EMAIL", CODER, {}, ".step", "sekarang tampil di halaman laporan pelapor", "sudah bertanya"),
]


def work(browser, url):
    """The lists must hold what waits for staff, and say why."""
    hub = Hub(browser, url, viewport={"width": 1280, "height": 900})
    page = hub.open("tiket?situs=PJ-MELATI")
    row = page.locator('[data-id="TK-PASTI"]')
    expect(row).to_contain_text("Perlu dikerjakan")
    row.click()
    expect(page.locator(".now")).to_contain_text("masalahnya dibuka lagi")
    # A confirmed report stands for its own fix, so it cannot move to another problem.
    assert page.get_by_role("button", name="Gabungkan ke masalah ini").count() == 0
    page = hub.open("tiket/TK-BARU?status=semua")
    page.get_by_role("button", name="Gabungkan ke masalah ini").click()
    expect(page.get_by_role("alert").filter(has_text="sudah ditutup")).to_be_visible()
    # The reporter wrote, then said yes. Nobody answered the message.
    page = hub.open("tiket/TK-BERES")
    expect(page.locator(".now")).to_contain_text("Pelapor menulis lagi")

    # Sent to staff again, an earlier reply no longer means that the reporter is awaited.
    page = hub.open("tiket/TK-SLIP", IT)
    page.get_by_role("textbox", name="Balasan untuk pelapor").fill("Coba buka dari Edge ya.")
    page.get_by_role("button", name="Kirim balasan").click()
    expect(page.locator(".now")).to_contain_text("Menunggu tanggapan pelapor")
    page.get_by_role("button", name="Tutup tiket").click()
    page.get_by_role("dialog").get_by_role("textbox").fill("Sudah beres.")
    page.get_by_role("dialog").get_by_role("button", name="Tutup tiket").click()
    page.get_by_role("button", name="Buka lagi untuk petugas").click()
    expect(page.locator(".now")).to_contain_text("Menunggu seseorang dari tim")

    # A person still handles this report, although its problem also has a proposal.
    page = hub.open("")
    todo = page.locator(".todo")
    expect(todo).not_to_contain_text("Habis login layarnya putih")
    hub.context.request.post(url + "/api/tickets/TK-AKUN/route", data={"to": "it"}, headers={"X-CSRF-Token": "mock-token"})
    page.reload()
    hub.settle()
    page.get_by_role("button", name=re.compile("tiket lagi")).click()
    expect(todo).to_contain_text("Habis login layarnya putih")
    # One page holds 50. The rest is in the list of tickets, and no number is made up.
    page = hub.open("", crowd=60)
    more = page.get_by_role("link", name="Lihat semua tiket")
    expect(more).to_have_attribute("href", "#/tiket")
    assert page.get_by_role("button", name=re.compile("tiket lagi")).count() == 0

    # An address pasted into a tab that is in use opens its own page.
    for address, heading in (("undangan/Qm7uV0xk", "Gabung ke Nusantara Digital"), ("sandi/H2nP8s", "Buat kata sandi baru")):
        for name in ("Tiket", "Tim"):
            page = hub.open("")
            for step in ("Tiket", "Tim")[:1 if name == "Tiket" else 2]:
                page.locator(".rail").get_by_role("link", name=re.compile("^" + step)).first.click()
            page.wait_for_timeout(50)
            page.evaluate("address => { location.hash = '#/' + address }", address)
            expect(page.get_by_role("heading", name=heading)).to_be_visible()
    hub.close()
    print("PASS work lists, reopened problems, pasted links")


def wording(browser, url):
    hub = Hub(browser, url, viewport={"width": 1280, "height": 900})
    wrong = []
    for address, person, options, selector, there, gone in SAYS:
        page = hub.open(address, person, **options)
        try:
            expect(page.locator(selector).first).to_contain_text(there, timeout=2500)
            expect(page.locator(selector).first).not_to_contain_text(gone, timeout=500)
        except AssertionError:
            wrong.append((address, there))
    assert not wrong, wrong

    page = hub.open("tiket?situs=PJ-CONTOH", OWNER, empty=True)
    assert "/sample/pk_" in page.get_by_role("link", name="Buka toko latihan").get_attribute("href")
    page = hub.open("tiket?status=waiting", OWNER)
    assert page.locator('[data-id="TK-TANYA"]').count() == 1 and page.locator('[data-id="TK-UJI"]').count() == 0

    page = hub.open("situs/PJ-PORTAL/kode", OWNER, folders=False)
    expect(page.get_by_role("button", name="Pakai folder di server")).to_be_disabled()

    # The practice shop has no folder to put a patch in.
    page = hub.open("masalah/PB-CONTOH", OWNER, freshAuth=True, cloud="scripted")
    page.get_by_role("button", name="Setujui", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Setujui perubahan").click()
    expect(page.locator(".step")).to_contain_text("Toko latihan memakai perbaikannya begitu masalah ini ditandai sudah dirilis")
    expect(page.locator(".step")).not_to_contain_text("git apply")
    expect(page.locator(".step")).not_to_contain_text("salinan kode")

    # The last message decides who is waited for.
    page = hub.open("tiket/TK-SLIP", IT)
    page.get_by_role("textbox", name="Balasan untuk pelapor").fill("Coba buka dari Edge ya.")
    page.get_by_role("button", name="Kirim balasan").click()
    expect(page.locator(".now")).to_contain_text("Sudah dibalas. Menunggu tanggapan pelapor.")

    # A button that is switched off under the pointer looks switched off.
    page = hub.open(SITE + "/batas", OWNER)
    page.get_by_label("Laporan per hari").fill("150")
    save = page.get_by_role("button", name="Simpan batas")
    save.click()
    expect(save).to_be_disabled()
    page.wait_for_timeout(300)
    color = "e => getComputedStyle(e).backgroundColor"
    under = save.evaluate(color)
    page.mouse.move(0, 0)
    page.wait_for_timeout(300)
    assert under == save.evaluate(color), under
    hub.close()
    print("PASS sentences that must match what Tara does")


def sites(browser, url):
    hub = Hub(browser, url, viewport={"width": 1280, "height": 900})
    hub.page.add_init_script("""Object.defineProperty(navigator, 'clipboard',
        {value: {writeText: async text => { window.copied = text }}})""")
    page = hub.open("situs/baru")
    page.get_by_label("Nama situs").fill("Bengkel Sari")
    address = page.get_by_label("Alamat situs")
    address.fill("bengkel")
    page.get_by_role("button", name="Simpan dan lanjut").click()
    expect(page.get_by_role("alert")).to_contain_text("alamat lengkap")
    address.fill("bengkelsari.test/kontak")
    expect(page.get_by_text("https://bengkelsari.test", exact=True)).to_be_visible()
    page.get_by_role("button", name="Simpan dan lanjut").click()
    expect(page.get_by_role("heading", name="Pasang satu kode ini")).to_be_visible()
    page.get_by_role("button", name="Salin", exact=True).click()
    assert page.evaluate("copied").startswith("<script src=")
    page.get_by_text("Catat juga error saat halaman dibuka").click()
    expect(page.locator(".snippet").filter(has_text="taraEarly")).to_be_visible()
    page.get_by_text("Situsmu menunggu semua berkas selesai dimuat?").click()
    late = page.locator(".snippet").filter(has_text='addEventListener("load"')
    expect(late).to_contain_text('tag.setAttribute("data-site", "pk_')
    expect(late).to_contain_text('tag.setAttribute("crossorigin", "")')
    expect(late).not_to_contain_text("async")
    page.screenshot(path=SHOTS / "situs-pasang-tambahan-1280-light.png", full_page=True)
    assert not axe(page, "extra snippets")
    page.set_viewport_size({"width": 360, "height": 780})
    no_page_scroll(page, "extra snippets 360")
    page.set_viewport_size({"width": 1280, "height": 900})
    page.get_by_role("radio", name="React atau Next").check()
    expect(page.locator(".snippet").first).to_contain_text("next/script")
    page.get_by_role("radio", name="WordPress").check()
    expect(page.locator(".snippet").first).to_contain_text("wp_footer")
    page.get_by_role("button", name="Salin instruksi untuk developer").click()
    copied = page.evaluate("copied")
    assert "frame-src" in copied and "klik tombol laporan" in copied and "judul halaman" in copied and "hanya mencatat" not in copied

    # Minutes pass without a sign of the script.
    page.clock.install()
    page.get_by_role("link", name="Sudah dipasang, periksa").click()
    expect(page.locator(".checks > li")).to_have_count(4)
    assert page.get_by_text("Belum terlihat setelah satu menit").count() == 0
    page.clock.run_for(62_000)
    expect(page.get_by_text("Belum terlihat setelah satu menit")).to_be_visible()
    expect(page.locator(".check")).to_contain_text("Content-Security-Policy")
    expect(page.locator(".check")).to_contain_text("Tombolnya sudah terlihat? Klik sekali")
    page.screenshot(path=SHOTS / "situs-baru-lambat-1280-light.png", full_page=True)

    page = hub.open("situs/PJ-PORTAL/kode", OWNER, cloud="tinfoil")
    expect(page.get_by_role("radio", name=re.compile("^Cloud"))).to_be_disabled()
    page.get_by_role("button", name="Hubungkan GitHub").click()
    page.get_by_role("textbox", name="Kata sandi").fill(PASSWORD)
    page.get_by_role("button", name="Lanjutkan").click()
    # A repository of another account needs the app there first.
    expect(page.get_by_role("link", name="Pasang atau atur aplikasinya di GitHub")).to_have_attribute("href", "https://github.com/apps/contoh")
    page.get_by_label("Repository situs ini").select_option(label="nusantara/portal")
    page.get_by_role("button", name="Hubungkan repository").click()
    expect(page.get_by_text("Hanya membaca")).to_be_visible()
    page.get_by_role("radio", name=re.compile("^Cloud")).check()
    expect(page.locator(".access")).to_contain_text("Tinfoil")
    expect(page.locator(".access")).to_contain_text("pihak ketiga")
    expect(page.locator(".access + .notice")).to_contain_text("Isi laporan")
    page.get_by_role("button", name="Simpan pilihan").click()
    expect(page.get_by_text("Akses kode menyala")).to_be_visible()

    page = hub.open(SITE + "/identitas", freshAuth=True)
    page.get_by_role("button", name="Ganti rahasia").click()
    page.get_by_role("dialog").get_by_role("button", name="Ganti rahasia").click()
    expect(page.get_by_text("contoh-rahasia-identitas")).to_be_visible()
    page = hub.open(SITE + "/bahaya", freshAuth=True)
    page.get_by_role("button", name="Hapus situs ini").click()
    gone = page.get_by_role("button", name="Hapus permanen")
    expect(gone).to_be_disabled()
    page.get_by_role("textbox").fill("Toko Melati")
    gone.click()
    expect(page.get_by_role("heading", name="Yang perlu kamu tangani")).to_be_visible()
    assert page.locator(".rail").get_by_text("Toko Melati").count() == 0

    page = hub.open(SITE + "/catatan")
    page.get_by_role("button", name="Tulis catatan").click()
    page.get_by_label("Pertanyaan atau judul").fill("Jam buka toko")
    page.get_by_label("Jawaban untuk pelapor").fill("Senin sampai Sabtu, jam 9 sampai 5 sore.")
    page.get_by_role("button", name="Simpan catatan").click()
    expect(page.locator(".notes > li")).to_have_count(3)
    page.get_by_role("button", name="Hapus Jam buka toko").click()
    page.get_by_role("dialog").get_by_role("button", name="Hapus catatan").click()
    expect(page.locator(".notes > li")).to_have_count(2)

    page = hub.open("tim")
    page.get_by_role("button", name="Undang anggota").click()
    page.get_by_role("dialog").get_by_text("Pilih situs").click()
    make = page.get_by_role("button", name="Buat tautan undangan")
    expect(make).to_be_disabled()
    page.get_by_role("checkbox", name="Portal Karyawan").check()
    make.click()
    expect(page.get_by_role("dialog")).to_contain_text("#/undangan/")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Undang anggota")).to_be_focused()
    page.get_by_role("button", name="Keluarkan Bagas Pratama").click()
    page.get_by_role("button", name="Keluarkan dari tim").click()
    expect(page.locator(".people > li")).to_have_count(2)
    hub.close()
    print("PASS site setup, code access, identity, deletion, notes, team")


def account(browser, url):
    hub = Hub(browser, url, viewport={"width": 360, "height": 780}, color_scheme="light", has_touch=True, is_mobile=True)
    page = hub.open("masuk", None)
    page.get_by_label("Email").fill("pemilik@contoh.test")
    page.get_by_label("Kata sandi").fill("salah")
    page.get_by_role("button", name="Masuk").click()
    expect(page.get_by_role("alert").filter(has_text="tidak cocok")).to_be_visible()
    expect(page.get_by_label("Email")).to_have_value("pemilik@contoh.test")
    page.get_by_label("Kata sandi").fill(PASSWORD)
    page.get_by_role("button", name="Masuk").click()
    expect(page.get_by_role("heading", name="Yang perlu kamu tangani")).to_be_visible()
    small = page.evaluate("""() => [...document.querySelectorAll('.tabbar > *, main .button')].filter(e => e.getClientRects().length)
        .filter(e => e.getBoundingClientRect().height < 43.5).map(e => e.textContent)""")
    assert not small, small
    menu = page.get_by_role("button", name="Menu")
    menu.click()
    page.wait_for_timeout(250)
    page.screenshot(path=SHOTS / "menu-360-light.png")
    assert not axe(page, "menu")
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    menu.click()
    page.get_by_role("dialog").get_by_role("link", name=re.compile("Rani Wijaya")).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.get_by_role("radio", name="Gelap").check()
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "dark"
    page.reload()
    hub.settle()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.get_by_role("radio", name="Ikuti perangkat").check()
    # Chrome offers installation through this event. Its real prompt needs a person.
    page.evaluate("""() => { const event = new Event('beforeinstallprompt', {cancelable: true});
        event.prompt = async () => { window.prompted = true }; event.userChoice = Promise.resolve({outcome: 'accepted'}); window.dispatchEvent(event) }""")
    page.get_by_role("button", name="Pasang aplikasi").click()
    assert page.evaluate("prompted")
    icons = page.evaluate("""async () => { const manifest = await (await fetch('/manifest.webmanifest')).json();
        return Promise.all(manifest.icons.map(async icon => { const image = new Image(); image.src = icon.src; await image.decode();
        return `${image.naturalWidth}x${image.naturalHeight}` === icon.sizes })) }""")
    assert icons == [True, True, True]
    refused = []
    page.on("response", lambda reply: refused.append(reply.url) if reply.status == 401 else None)
    page.get_by_role("button", name="Keluar").click()
    expect(page.get_by_role("heading", name="Masuk ke Tara")).to_be_visible()
    page.wait_for_timeout(300)
    assert not refused and page.get_by_text("Sesimu sudah berakhir").count() == 0, refused
    hub.close()

    # Reduced motion: the elephant holds still.
    hub = Hub(browser, url, reduced_motion="reduce")
    page = hub.open("masuk", None)
    expect(page.locator("canvas.tara")).to_have_attribute("data-mascot", "idle")
    hub.close()
    print("PASS sign-in, mobile menu, theme, installation, sign-out, reduced motion")


def run():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    only = sys.argv[2] if len(sys.argv) > 2 else None
    if what == "all":
        shutil.rmtree(SHOTS, ignore_errors=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    with server() as url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            if what in ("all", "shots"):
                shots(browser, url, only)
            if what in ("all", "flows"):
                for check in (inbox, approval, moves, work, wording, sites, account):
                    if not only or only == check.__name__:
                        check(browser, url)
        finally:
            browser.close()


if __name__ == "__main__":
    run()
