"""The 12 steps of the test panel in a real browser. Run it from the project root while a freshly reset kit is running.

powershell -ExecutionPolicy Bypass -File kit/start.ps1 -Reset
.venv/Scripts/python.exe -X utf8 kit/check_flow.py
"""
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
KIT, SHOTS = ROOT / "var" / "kit", ROOT / ".local" / "kit-shots"
HUB, PUBLIC = "http://localhost:8080", "http://127.0.0.1:8080"
TOKO, KANTOR, SALINAN = (f"http://127.0.0.1:{port}" for port in (5101, 5102, 5103))
AXE = (ROOT / "hub/node_modules/axe-core/axe.min.js").read_text(encoding="utf8")
expect.set_options(timeout=15_000)


class Browser:
    """One person's browser. Script errors and policy violations fail the check when it closes."""
    # The sample sites fail on purpose, and refused requests are part of the story.
    EXPECTED = re.compile(r"Failed to load resource|status of (?:401|403|409|422|500)")

    def __init__(self, chrome, width=1280, height=860):
        self.context = chrome.new_context(viewport={"width": width, "height": height}, locale="id-ID", accept_downloads=True)
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.noise = []
        self.context.on("console", lambda m: self.noise.append(m.text) if m.type in ("error", "warning") else None)
        self.context.on("weberror", lambda e: self.noise.append(str(e.error)))
        self.page = self.context.new_page()

    def close(self):
        rest = [line for line in self.noise if not self.EXPECTED.search(line)]
        assert not rest, rest
        self.context.close()


class Staff(Browser):
    def __init__(self, chrome, email, password, **size):
        super().__init__(chrome, **size)
        self.password = password
        self.page.goto(HUB)
        self.page.get_by_label("Email").fill(email)
        self.page.get_by_label("Kata sandi").fill(password)
        self.page.get_by_role("button", name="Masuk", exact=True).click()
        expect(self.page.get_by_role("heading", name="Yang perlu kamu tangani")).to_be_visible()

    def go(self, address):
        self.page.goto("about:blank")
        self.page.goto(f"{HUB}/#/{address}")
        return self.page

    def confirm_password(self):
        """Tara asks again only when the last check is more than 15 minutes old."""
        box = self.page.get_by_role("dialog").locator('input[type="password"]')
        if box.count():
            box.fill(self.password)

    def panel(self, name):
        return self.go("uji").locator(".kit-sites > li").filter(has=self.page.get_by_role("heading", name=name, exact=True))

    def proposal(self, problem):
        found = self.context.request.get(f"{HUB}/api/problems/{problem}").json()["proposal"]
        return found and found["id"]

    def analyse(self, problem):
        page = self.go("masalah/" + problem)
        page.get_by_role("button", name="Cari penyebab di kode").click()
        expect(page.locator(".decision")).to_be_visible(timeout=30_000)
        return page


class Reporter(Browser):
    def report(self, site, message, act=None):
        """Use the button on the site and return the address of the status page."""
        page = self.page
        page.goto(site)
        if act:
            act(page)
        page.locator("tara-widget button.open").click()
        form = page.frame_locator("tara-widget iframe")
        form.get_by_label("Apa yang terjadi?").fill(message)
        form.get_by_role("button", name="Kirim laporan").click()
        expect(form.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        return form

    def status_page(self, form):
        form.get_by_role("button", name="Salin tautan laporan").click()
        copied = form.locator(".foot + .hint")
        expect(copied).to_contain_text("bisa membuka laporanmu")
        return self.page.evaluate("navigator.clipboard.readText()")


def shot(page, name):
    page.wait_for_timeout(250)
    page.screenshot(path=SHOTS / f"{name}.png", full_page=True)


def axe(page, name):
    page.evaluate(AXE)
    found = page.evaluate("""async () => (await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa','wcag22aa']}}))
        .violations.map(v => [v.id, v.nodes.map(n => n.target + ' ' + n.failureSummary)])""")
    assert not found, (name, found)


def pay(page):
    page.get_by_role("button", name="Bayar").click()
    expect(page.locator("#result")).to_contain_text("Pesanan belum bisa diproses")


def git(*args):
    return subprocess.run(["git", *args], cwd=KIT / "repos" / "toko", capture_output=True, text=True, check=True).stdout.strip()


def flow(chrome, passwords):
    done = lambda number, text: print(f"PASS {number:>2}  {text}", flush=True)
    owner = Staff(chrome, "pemilik@contoh.test", passwords[0])
    page = owner.go("")
    assert page.locator(".sites-table").get_by_text("Toko Melati").count() == 0, "Start the kit with -Reset before this check."
    shot(page, "00-ringkasan")
    owner.go("uji").get_by_text("12 langkah").click()
    expect(page.locator(".kit-steps li")).to_have_count(12)
    shot(page, "00-panel-uji")
    axe(page, "panel")

    page = owner.go("situs/baru")
    page.get_by_label("Nama situs").fill("Toko Melati")
    page.get_by_label("Alamat situs").fill(TOKO)
    page.get_by_role("button", name="Simpan dan lanjut").click()
    expect(page.get_by_role("heading", name="Pasang satu kode ini")).to_be_visible()
    snippet = page.locator(".snippet code").first.inner_text()
    assert snippet.startswith(f'<script src="{PUBLIC}/widget/v1.js" data-site="pk_') and " crossorigin" in snippet
    project = re.search(r"id=(PJ-\w+)", page.url)[1]
    shot(page, "01-kode-pemasangan")
    done(1, "situs ditambahkan dan kode pemasangan tampil")

    box = owner.panel("Toko Melati")
    box.get_by_label("Kode pemasangan").fill('<script src="https://jahat.example/widget/v1.js" data-site="pk_0123456789"></script>')
    box.get_by_role("button", name="Simpan kode").click()
    expect(box.get_by_role("alert")).to_contain_text("Tempel satu tag script")
    shot(page, "02-tag-ditolak")
    box.get_by_label("Kode pemasangan").fill(snippet)
    box.get_by_role("button", name="Simpan kode").click()
    expect(page.get_by_text("Kode tersimpan")).to_be_visible()
    page = owner.go(f"situs/baru?id={project}&langkah=3")
    with owner.context.expect_page() as opened:
        page.get_by_role("button", name="Buka situs dan periksa").click()
    tested = opened.value.frame_locator("tara-widget iframe")
    tested.get_by_role("button", name="Kirim laporan uji").click()
    expect(tested.get_by_role("heading", name=re.compile("masuk"))).to_be_visible()
    shot(opened.value, "02-laporan-uji")
    opened.value.close()
    expect(page.get_by_text("Tara sudah terpasang")).to_be_visible()
    shot(page, "02-pemasangan-lengkap")
    done(2, "tag asing ditolak, tag Tara terpasang dan pemasangan terdeteksi")

    box = owner.panel("Salinan Toko Melati")
    box.get_by_label("Kode pemasangan").fill(snippet)
    box.get_by_role("button", name="Simpan kode").click()
    expect(page.get_by_text("Kode tersimpan")).to_be_visible()
    ani = Reporter(chrome)
    ani.page.goto(SALINAN)
    ani.page.locator("tara-widget button.open").click()
    expect(ani.page.frame_locator("tara-widget iframe").get_by_role("heading", name="Formulir belum aktif di alamat ini")).to_be_visible()
    shot(ani.page, "03-alamat-tidak-terdaftar")
    page = owner.go(f"situs/{project}/pasang")
    expect(page.get_by_text("Ada alamat yang belum terdaftar")).to_be_visible()
    done(3, "alamat yang tidak terdaftar ditolak dan terlihat oleh pemilik")

    form = ani.report(TOKO, "Saya klik Bayar tapi pesanannya tidak jadi", pay)
    shot(ani.page, "04-laporan-masuk")
    status = ani.status_page(form)
    assert status.startswith(PUBLIC + "/t/#"), status
    ani.page.goto(status)
    expect(ani.page.locator(".status")).to_contain_text("Perlu perbaikan")
    text = ani.page.locator("body").inner_text()
    assert not re.search(r"shipping|\.py|PB-|500|Bagas", text), text
    done(4, "pesanan gagal, laporan masuk dan ditandai perlu perbaikan")

    budi = Reporter(chrome, width=360, height=740)
    form = budi.report(TOKO, "Checkout error terus di HP", pay)
    shot(budi.page, "05-pelapor-hp")
    second = budi.status_page(form)
    dev = Staff(chrome, "developer@contoh.test", passwords[1])
    page = dev.go(f"tiket?situs={project}")
    page.locator(".rows > li").filter(has_text="Checkout error terus di HP").get_by_role("link").first.click()
    expect(page.get_by_text("POST /api/orders").first).to_be_visible()
    shot(page, "05-tiket")
    problem = re.search(r"PB-\w+", page.content())[0]
    page = dev.go("masalah/" + problem)
    expect(page.locator(".problem-meta")).to_contain_text("2 laporan")
    done(5, "laporan kedua masuk ke masalah yang sama")

    page = owner.go(f"situs/{project}/kode")
    page.get_by_role("button", name="Pakai folder di server").click()
    page.get_by_role("dialog").get_by_label("Folder", exact=True).fill("toko")
    page.get_by_role("dialog").get_by_role("button", name="Hubungkan folder").click()
    expect(page.get_by_text("Folder di server ini")).to_be_visible()
    page.get_by_role("radio", name=re.compile("Cloud tanpa penyimpanan")).check()
    page.get_by_role("button", name="Simpan pilihan").click()
    expect(page.get_by_text("Akses kode menyala")).to_be_visible()
    shot(page, "06-akses-kode")
    done(6, "repository terhubung dan akses kode menyala")

    page = dev.analyse(problem)
    expect(page.locator(".diff")).to_contain_text("default=0")
    expect(page.locator(".problem-main")).to_contain_text("Mode uji")
    expect(page.locator(".decision")).to_contain_text("Belum diuji")
    shot(page, "07-usulan")
    axe(page, "proposal")
    overview = owner.go("")
    expect(overview.get_by_role("link", name=re.compile("Tinjau usulan"))).to_be_visible()
    shot(overview, "07-ringkasan-pemilik")
    page.get_by_role("button", name="Kembalikan dengan alasan").click()
    page.get_by_role("dialog").get_by_role("textbox").fill("Tolong cek juga pesanan yang ongkirnya normal.")
    page.get_by_role("dialog").get_by_role("button", name="Kembalikan", exact=True).click()
    expect(page.locator(".history").first).to_contain_text("Dikembalikan")
    done(7, "usulan dibuat, diberi label mode uji, lalu dikembalikan")

    page = dev.analyse(problem)
    before = git("rev-parse", "HEAD")
    box = dev.panel("Toko Melati")
    box.get_by_role("button", name="Ubah kode").click()
    expect(page.get_by_text("Kode berubah")).to_be_visible()
    assert git("rev-parse", "HEAD") != before
    page = dev.go("masalah/" + problem)
    page.get_by_role("button", name="Setujui", exact=True).click()
    dev.confirm_password()
    page.get_by_role("dialog").get_by_role("button", name="Setujui perubahan").click()
    expect(page.get_by_role("dialog")).to_contain_text("Kodenya sudah berubah")
    shot(page, "08-usulan-kedaluwarsa")
    done(8, "perubahan kode membuat usulan kedaluwarsa")

    old = dev.proposal(problem)
    page.get_by_role("dialog").get_by_role("button", name="Cari lagi di versi terbaru").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    # The outdated proposal stays on screen until the page refreshes, so wait for a new one by its number.
    for _ in range(60):
        if dev.proposal(problem) not in (None, old):
            break
        page.wait_for_timeout(250)
    assert dev.proposal(problem) not in (None, old)
    page = dev.go("masalah/" + problem)
    page.get_by_role("button", name="Setujui", exact=True).click()
    dev.confirm_password()
    page.get_by_role("dialog").get_by_role("button", name="Setujui perubahan").click()
    expect(page.get_by_role("heading", name="Disetujui, belum dirilis")).to_be_visible()
    shot(page, "09-disetujui")
    with page.expect_download() as pending:
        page.get_by_role("button", name="Unduh patch").click()
    subprocess.run(["git", "apply", "--check", str(pending.value.path())], cwd=KIT / "repos" / "toko", check=True)
    box = dev.panel("Toko Melati")
    expect(box).to_contain_text("sudah disetujui dan belum dipasang")
    shot(page, "09-panel-siap-pasang")
    box.get_by_role("button", name="Pasang usulan").click()
    expect(box).to_contain_text("sudah terpasang")
    page = dev.go("masalah/" + problem)
    page.get_by_label("Versi").fill("1.1")
    page.get_by_role("button", name="Tandai sudah dirilis").click()
    expect(page.get_by_role("heading", name="Menunggu kepastian")).to_be_visible()
    budi.page.goto(TOKO)
    budi.page.get_by_role("button", name="Bayar").click()
    expect(budi.page.locator("#result")).to_contain_text("Ongkir gratis, total Rp201.000")
    shot(budi.page, "09-toko-sembuh")
    done(9, "patch bisa diterapkan, terpasang di toko, dan dirilis")

    ani.page.goto(status)
    expect(ani.page.get_by_role("heading", name="Sudah bisa?")).to_be_visible()
    shot(ani.page, "10-sudah-bisa")
    ani.page.get_by_role("button", name="Masih bermasalah").click()
    ani.page.get_by_label("Apa yang masih salah?").fill("Tadi masih gagal di komputer saya")
    ani.page.get_by_role("button", name="Kirim", exact=True).click()
    expect(ani.page.locator(".status")).to_contain_text("Perlu perbaikan")
    page = dev.go("masalah/" + problem)
    expect(page.locator(".timeline")).to_contain_text("masih bermasalah")
    shot(page, "10-dibuka-lagi")
    page.get_by_text("Perbaikannya sudah terpasang?").click()
    page.get_by_role("button", name="Tandai sudah dirilis").click()
    expect(page.get_by_role("heading", name="Menunggu kepastian")).to_be_visible()
    budi.page.goto(second)
    budi.page.get_by_role("button", name="Ya, sudah").click()
    expect(budi.page.locator(".status")).to_contain_text("Selesai")
    shot(budi.page, "10-selesai")
    page = dev.go("masalah/" + problem)
    expect(page.get_by_role("heading", name="Perbaikan sudah dipastikan")).to_be_visible()
    shot(page, "10-dipastikan")
    done(10, "masih bermasalah membuka lagi, lalu Ya memastikan perbaikan")

    def without_reason(page):
        page.get_by_role("button", name="Kirim pengajuan").click()
        expect(page.locator("#result")).to_contain_text("Alasan cuti wajib diisi")
    form = ani.report(KANTOR, "Formulir cuti menolak pengajuan saya, katanya alasan wajib diisi", without_reason)
    expect(form.locator("main")).to_contain_text("Tulis alasan singkat")
    shot(ani.page, "11-dijawab-catatan")

    def with_reason(page):
        page.get_by_label("Alasan").fill("Keperluan keluarga")
        page.get_by_role("button", name="Kirim pengajuan").click()
        expect(page.locator("#result")).to_contain_text("tidak bisa ditampilkan")
        expect(page.locator("#saved")).to_contain_text("Ratna Dewi")
    form = ani.report(KANTOR, "Sudah kirim cuti tapi buktinya tidak muncul", with_reason)
    expect(form.locator(".status")).to_contain_text("Perlu perbaikan")
    page = dev.go("tiket")
    page.locator(".rows > li").filter(has_text="buktinya tidak muncul").get_by_role("link").first.click()
    office = page.locator('a[href*="masalah/PB-"]').first.get_attribute("href").split("/")[-1]
    page = dev.analyse(office)
    expect(page.locator(".diff")).to_contain_text("Pengurus yayasan")
    shot(page, "11-usulan-kantor")
    done(11, "aturan dijawab catatan, bukti yang gagal ditandai perlu perbaikan")

    page = owner.go("uji")
    page.get_by_role("button", name="Matikan model").click()
    expect(page.get_by_role("heading", name="Model contoh mati")).to_be_visible()
    form = ani.report(KANTOR, "Kenapa nama saya salah tulis di daftar pegawai?")
    expect(form.locator(".status")).to_contain_text("Diperiksa petugas")
    shot(ani.page, "12-model-mati")
    page.get_by_role("button", name="Nyalakan model").click()
    expect(page.get_by_role("heading", name="Model contoh menyala")).to_be_visible()
    page = owner.go("aktivitas")
    expect(page.locator(".audit").first).to_contain_text("disetujui")
    shot(page, "12-aktivitas")
    done(12, "tanpa model, laporan tetap tersimpan dan menunggu petugas")

    owner.page.set_viewport_size({"width": 360, "height": 740})
    for name, address in (("ringkasan", ""), ("panel-uji", "uji"), ("masalah", "masalah/" + office)):
        page = owner.go(address)
        page.wait_for_timeout(700)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        shot(page, f"13-hp-{name}")
    for person in (owner, dev, ani, budi):
        person.close()
    print("PASS     tidak ada error di konsol, dan halaman tidak melebar di layar 360 piksel")


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    passwords = re.findall(r"Kata sandi\s+(\S+)", (KIT / "accounts.txt").read_text(encoding="utf-8"))
    with sync_playwright() as play:
        # An installed browser, so that nothing has to be downloaded.
        for channel in ("chrome", "msedge"):
            try:
                chrome = play.chromium.launch(channel=channel)
                break
            except Exception:
                continue
        else:
            sys.exit("Chrome atau Edge diperlukan untuk pemeriksaan ini.")
        flow(chrome, passwords)
        chrome.close()


if __name__ == "__main__":
    main()
