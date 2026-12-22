"""Run python -m scripts.handout_captures with an existing portal build and local Chromium."""

import csv
import io
import re
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from shop.main import create_app
from tara.ops import release_confirmation

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "output/pdf/assets"
FORM_REPORT = "Habis klik Kirim, kok muncul error?"


@contextmanager
def local_app():
    with tempfile.TemporaryDirectory(prefix="tara-handouts-") as data, socket.socket() as sock:
        app = create_app(Path(data), env={"WRITE_ENABLED": "true"}, background=True)
        assert app.state.tara.gateway is None and not app.state.jira.configured
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("Local portal did not start")
                time.sleep(.05)
            yield app.state.tara, f"http://127.0.0.1:{sock.getsockname()[1]}/"
        finally:
            server.should_exit = True
            thread.join(10)


def excerpt(page, name, *items, margin=10):
    path = ASSETS / f"{name}.png"
    viewport = page.viewport_size
    if name in {"wajib", "gagal", "ekspor", "periode", "bukti"}:
        page.set_viewport_size({"width": 490, "height": 850})
    page.mouse.move(0, 0)
    page.evaluate("document.fonts.ready")
    clip = None
    if items:
        boxes = [page.locator(item).bounding_box() for item in items]
        x = max(0, min(rect["x"] for rect in boxes) - margin)
        y = max(0, min(rect["y"] for rect in boxes) - margin)
        right = max(rect["x"] + rect["width"] for rect in boxes) + margin
        bottom = max(rect["y"] + rect["height"] for rect in boxes) + margin
        clip = {"x": x, "y": y, "width": right - x, "height": bottom - y}
    page.screenshot(path=path, clip=clip, full_page=bool(clip), animations="disabled", caret="hide")
    page.set_viewport_size(viewport)
    print(name, flush=True)


def report(page, text, status):
    page.get_by_test_id("report-current").click()
    page.get_by_test_id("report-input").fill(text)
    page.get_by_test_id("report-submit").click()
    expect(page.get_by_test_id("ticket-status")).to_have_text(status, timeout=12000)
    return page.url.split("/")[-1]


def broken_form(page):
    page.get_by_test_id("app-forms").click()
    page.get_by_test_id("forms-topic").select_option(label="Panduan merek")
    page.get_by_test_id("forms-submit").click()
    expect(page.get_by_test_id("forms-error")).to_contain_text("Halaman konfirmasi gagal dimuat.")


def download(page, period):
    expect(page.get_by_test_id("file-status")).to_have_text("File CSV siap diunduh.")
    with page.expect_download() as capture:
        page.get_by_test_id("download-csv").click()
    file = capture.value
    assert file.suggested_filename == f"laporan-mingguan-{period}.csv"
    payload = file.path().read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(payload), strict=True))
    assert len(rows) == 8 and all(len(row) == 3 for row in rows)
    assert rows[2][0] == f"Jakarta, Bandung {period:02}" and rows[3][0] == f'Kelas "Dasar" {period:02}'
    return payload


def capture(browser, engine, url):
    def member():
        context = browser.new_context(viewport={"width": 1100, "height": 730}, device_scale_factor=2,
                                      locale="id-ID", reduced_motion="reduce", service_workers="block")
        context.grant_permissions([])
        context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
        page = context.new_page()
        page.set_default_timeout(8500)
        return page

    first, second = member(), member()
    first.goto(url + "tara/")
    expect(first.get_by_text("Belum ada tiket")).to_be_visible()
    excerpt(first, "portal")
    first.get_by_test_id("invite-open").click()
    expect(first.get_by_test_id("invite-copy")).to_be_visible()
    excerpt(first, "undangan", "dialog", margin=0)
    first.get_by_test_id("invite-copy").click()
    invitation = first.get_by_test_id("invite-link").input_value()
    assert invitation.startswith(url + "tara/#gabung/")
    first.keyboard.press("Escape")
    second.goto(invitation)
    second.get_by_test_id("join-accept").click()
    expect(second.get_by_test_id("report-input")).to_be_visible()

    first.get_by_test_id("report-input").fill("Kok angkanya beda?")
    first.get_by_test_id("report-project").select_option("reports")
    first.get_by_test_id("report-submit").click()
    expect(first.get_by_test_id("report-guidance")).to_be_visible()
    excerpt(first, "perjelas", ".composer")

    first.get_by_test_id("app-forms").click()
    first.get_by_test_id("forms-submit").click()
    expect(first.get_by_test_id("forms-error")).to_contain_text("Pilih dokumen")
    excerpt(first, "wajib", ".app-form", ".app-help")
    report(first, FORM_REPORT, "Dijelaskan")
    excerpt(first, "penjelasan", ".summary")
    broken_form(first)
    excerpt(first, "gagal", ".app-form", ".app-help")
    first_id = report(first, FORM_REPORT, "Perlu pengembang")
    first_url = first.url
    excerpt(first, "alih", ".summary")
    excerpt(first, "penyebab", "[data-testid=step-code] .step-body")
    excerpt(first, "bukti", ".context section:first-child")
    problem = first.locator(".identifier .ref").first.inner_text()
    assert re.fullmatch(r"PB-[A-F0-9]{10}", problem)
    broken_form(second)
    second_id = report(second, "Kok gagal pas ngirim ya", "Perlu pengembang")
    assert first_id != second_id and second.locator(".identifier .ref").first.inner_text() == problem
    assert second.request.get(url + "api/tara/tickets/" + first_id).status == 404

    first.get_by_test_id("app-reports").click()
    expect(first.get_by_test_id("file-status")).to_contain_text("Ekspor gagal")
    excerpt(first, "ekspor", ".report-file", ".app-help")
    report(first, "Laporan kok ga bisa diunduh ya?", "Terverifikasi")
    excerpt(first, "uji", "[data-testid=step-verify]:has(.excerpt) .step-body")
    excerpt(first, "pulih", ".summary")
    first.get_by_text("Buka aplikasi", exact=True).click()
    old = download(first, 1)
    second.get_by_test_id("app-reports").click()
    assert download(second, 1) == old
    second.get_by_test_id("generate-report").click()
    expect(second.get_by_text("Periode 2", exact=True)).to_be_visible()
    new = download(second, 2)
    assert old != new
    first.reload()
    assert download(first, 2) == new
    excerpt(first, "periode", ".report-file", ".app-help")
    first.get_by_test_id("custom-toggle").click()
    entry = ['Festival "Sore", Palu\nSesi B', '373', '51']
    for field, value in zip(("name", "visits", "signups"), entry, strict=True):
        first.locator(f'.campaign-form [name="{field}"]').fill(value)
    first.evaluate("window.scrollTo(0, 0)")
    excerpt(first, "kampanye", ".campaign-tools details:last-child")
    first.get_by_test_id("generate-custom").click()
    expect(first.get_by_text("Periode 3", exact=True)).to_be_visible()
    expect(first.get_by_test_id("source-data")).to_be_visible()
    first.evaluate("window.scrollTo(0, 0)")
    excerpt(first, "sumber", ".campaign-tools details:first-child")
    with first.expect_download() as capture:
        first.get_by_test_id("download-csv").click()
    assert capture.value.suggested_filename == "laporan-mingguan-3.csv"
    payload = capture.value.path().read_text(encoding="utf-8-sig")
    assert list(csv.reader(io.StringIO(payload), strict=True))[1:] == [entry]
    first.get_by_test_id("compose").click()
    first.get_by_test_id("report-project").select_option("other")
    first.get_by_test_id("report-input").fill("Webnya nggak bisa dibuka")
    first.get_by_test_id("report-submit").click()
    expect(first.get_by_test_id("ticket-status")).to_have_text("Perlu tim IT")
    first.get_by_test_id("inbox-all").click()
    expect(first.locator(".ticket-list li")).to_have_count(4)
    excerpt(first, "kotak", ".inbox .tools", ".inbox .ticket-list")

    # Operator consent is simulated only inside this disposable database.
    approval = release_confirmation(engine, problem, "form-1.5", "UJI-17")
    assert approval["changed"] == 2 and approval["verified"]
    first.goto(first_url)
    expect(first.get_by_test_id("ticket-status")).to_have_text("Ditutup tim")
    excerpt(first, "ditutup", ".summary")
    first.get_by_text("Buka aplikasi", exact=True).click()
    expect(first.get_by_test_id("forms-confirmation")).to_contain_text("tersimpan.")
    first.get_by_test_id("forms-new").click()
    first.get_by_test_id("forms-topic").select_option(label="Materi presentasi")
    first.get_by_test_id("forms-submit").click()
    expect(first.get_by_test_id("forms-confirmation")).to_contain_text("tersimpan.")
    print("Shared incident, private tickets, three CSV periods and simulated approval verified.")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    with local_app() as (engine, origin), sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking"])
        try:
            print("Chromium", browser.version)
            capture(browser, engine, origin)
        finally:
            browser.close()
