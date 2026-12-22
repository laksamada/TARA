"""Run from the repo root after building portal/. Uses disposable storage and a local model only."""
import csv
import io
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from playwright.sync_api import expect, sync_playwright

from shop.main import create_app
from tara.ops import release_confirmation
from workapps.forms import FIXED

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / ".local"
AXE = (HERE / "node_modules/axe-core/axe.min.js").read_text(encoding="utf8")


@contextmanager
def server():
    OUTPUT.mkdir(exist_ok=True)
    assert (HERE / "dist/index.html").is_file(), "Build portal/ first."
    with TemporaryDirectory(dir=OUTPUT) as data, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        app = create_app(data, env={"MODEL_PROVIDER": "mock", "WRITE_ENABLED": "true"})
        instance = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=instance.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if instance.started:
                    break
                time.sleep(.025)
            assert instance.started, "Local server failed to start"
            yield f"http://127.0.0.1:{listener.getsockname()[1]}/tara/", app.state.tara
        finally:
            instance.should_exit = True
            thread.join(timeout=8)


def audit(page, view, width=1440):
    page.set_viewport_size({"width": width, "height": 900 if width > 850 else 844})
    page.evaluate("document.fonts.ready")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(230)
    page.screenshot(path=OUTPUT / f"{view}.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), view
    page.evaluate(AXE)
    issues = page.evaluate("""async () => {
        const tags = ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice'];
        const report = await axe.run(document, {runOnly: {type:'tag',values:tags}});
        return report.violations.map(issue => [issue.id, issue.nodes.map(n => n.target)]);
    }""")
    assert not issues, (view, issues)
    print(f"PASS {view} ({width}px)")


def test_mobile(page):
    page.emulate_media(reduced_motion="reduce")
    actor = page.locator("canvas.tara")
    expect(actor).to_have_attribute("data-mascot", "idle")
    still = actor.evaluate("canvas => canvas.toDataURL()")
    audit(page, "phone", 390)
    assert still == actor.evaluate("canvas => canvas.toDataURL()")
    menu = page.get_by_role("button", name="Buka menu")
    menu.press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    audit(page, "menu", 320)
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    page.emulate_media(reduced_motion="no-preference")
    expect(actor).to_have_attribute("data-mascot", "wave")
    page.wait_for_timeout(260)
    assert still != actor.evaluate("canvas => canvas.toDataURL()")
    audit(page, "desk")


def report(page, project, text, status):
    get = page.get_by_test_id
    expect(get("report-project")).to_have_value(project)
    get("report-input").fill(text)
    with page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/api/tara/tickets")) as create:
        get("report-input").press("Control+Enter")
    expect(get("ticket-status")).to_have_text(status, timeout=12000)
    return create.value.post_data_json


def forms(page):
    get = page.get_by_test_id
    get("app-forms").click()
    expect(get("forms-topic")).to_have_value("")
    get("forms-submit").click()
    expect(get("forms-error")).to_contain_text("Pilih dokumen")
    first = get("forms-error").locator(".ref").inner_text()
    get("report-current").click()
    expect(get("report-project")).to_have_value("forms")

    # A different tab submits a second request while the first report is still being written.
    second = page.context.new_page()
    second.goto(page.url.split("#")[0] + "#app/forms")
    second.get_by_test_id("forms-topic").select_option("Panduan merek")
    second.get_by_test_id("forms-submit").click()
    problem = second.get_by_test_id("forms-error")
    expect(problem).to_contain_text("Halaman konfirmasi")
    latest = problem.locator(".ref").inner_text()
    assert latest != first
    second.close()
    page.reload()
    body = report(page, "forms", "Kenapa nggak bisa kirim formulir?", "Dijelaskan")
    assert body["reference"] == first
    expect(get("step-action")).to_have_count(0)
    audit(page, "explained", 1024)
    get("app-forms").click()
    expect(get("forms-error")).to_contain_text(latest)
    audit(page, "forms")
    get("report-current").click()
    body = report(page, "forms", "Setelah klik Kirim, muncul error.", "Perlu pengembang")
    assert body["reference"] == latest
    expect(get("step-query")).to_contain_text("SELECT")
    expect(get("step-code").locator(".marked")).to_contain_text("ticket_id")
    expect(get("step-code").locator("figcaption")).to_contain_text("forms.py:")
    expect(get("step-handoff")).to_be_visible()
    audit(page, "handoff")
    audit(page, "handoff-mobile", 375)
    page.set_viewport_size({"width": 1366, "height": 820})


def download(page):
    with page.expect_download() as pending:
        page.get_by_test_id("download-csv").click()
    file = pending.value
    data = file.path().read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(data), strict=True))
    assert rows and all(len(row) == 3 for row in rows)
    assert any("," in row[0] for row in rows) and any('"' in row[0] for row in rows)
    return file.suggested_filename, rows


def reports(page):
    get = page.get_by_test_id
    get("app-reports").click()
    expect(get("download-csv")).to_be_disabled()
    audit(page, "reports")
    get("report-current").click()
    body = report(page, "reports", "Laporan mingguan nggak bisa diunduh.", "Terverifikasi")
    assert "reference" not in body
    expect(get("step-action")).to_be_visible()
    expect(get("step-verify").last).to_contain_text("regresi")
    audit(page, "resolved")
    audit(page, "resolved-small", 320)
    page.get_by_role("link", name="Buka aplikasi").click()
    expect(get("download-csv")).to_be_enabled()
    original, rows = download(page)
    get("generate-report").click()
    expect(page.locator(".file-title")).to_contain_text("Periode 2")
    next_file, next_rows = download(page)
    assert next_file != original and rows[1:] != next_rows[1:]
    audit(page, "reports-ready", 390)
    get("source-toggle").click()
    expect(get("source-data").locator("tbody tr")).to_have_count(7)
    get("custom-toggle").click()
    name = 'Tim "Utara", Maluku\n201'
    page.get_by_label("Nama kampanye").fill(name)
    page.get_by_label("Kunjungan", exact=True).fill("129")
    page.get_by_label("Pendaftaran", exact=True).fill("140")
    get("generate-custom").click()
    expect(page.get_by_role("alert")).to_contain_text("melebihi")
    expect(page.locator(".file-title")).to_contain_text("Periode 2")
    audit(page, "custom-guard", 320)
    page.get_by_label("Pendaftaran", exact=True).fill("17")
    get("generate-custom").click()
    expect(page.locator(".file-title")).to_contain_text("Periode 3")
    expect(get("source-data").locator("tbody tr")).to_have_count(1)
    file, entries = download(page)
    assert file == "laporan-mingguan-3.csv" and entries[1:] == [[name, "129", "17"]]
    audit(page, "custom-verified", 375)
    page.set_viewport_size({"width": 1440, "height": 900})


def intake(page):
    get = page.get_by_test_id
    get("compose").click()
    get("report-project").select_option("other")
    for message in ["Kenapa omzet turun?", "Ini gimana ya?"]:
        get("report-input").fill(message)
        get("report-submit").click()
        expect(get("report-guidance")).to_be_visible()
        expect(get("report-input")).to_have_value(message)
    audit(page, "clarification")
    message = "Saya nggak bisa masuk ke web kantor."
    sent = []

    def lose_response(route):
        if route.request.method != "POST":
            return route.continue_()
        sent.append(route.request.post_data_json)
        assert route.fetch().ok
        route.abort()

    page.route("**/api/tara/tickets", lose_response)
    get("report-input").fill(message)
    get("report-submit").click()
    expect(page.get_by_role("alert")).to_contain_text("Koneksi")
    page.unroute("**/api/tara/tickets", lose_response)
    body = report(page, "other", message, "Perlu tim IT")
    assert sent == [body]
    assert "reference" not in body
    expect(get("step-action")).to_have_count(0)
    audit(page, "it")
    get("inbox-all").click()
    items = page.locator(".ticket-list > li")
    expect(items).to_have_count(4)
    audit(page, "inbox")
    get("inbox-project").select_option("forms")
    expect(items).to_have_count(2)
    get("inbox-search").fill("setelah")
    expect(items).to_have_count(1)
    get("inbox-done").click()
    expect(items).to_have_count(2)
    get("inbox-handoff").click()
    expect(items).to_have_count(2)


def sharing(browser, sender):
    # Keep the private test link off the owner's system clipboard.
    sender.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async value => { window.copiedLink = value; }}
    })""")
    get = sender.get_by_test_id
    get("invite-open").click()
    audit(sender, "invite")
    get("invite-copy").click()
    expect(get("invite-copy")).to_have_text("Salin lagi")
    link = get("invite-link").input_value()
    assert sender.evaluate("window.copiedLink") == link
    sender.keyboard.press("Escape")
    sender.goto(link)
    expect(sender.get_by_role("status")).to_contain_text("sudah punya tiket")
    expect(get("join-accept")).to_have_count(0)
    get("join-cancel").click()
    expect(sender.locator(".ticket-list > li")).to_have_count(4)

    other = browser.new_page()
    other.goto(link)
    accept = other.get_by_test_id("join-accept")
    expect(accept).to_be_visible()
    audit(other, "join", 390)
    accept.click()
    expect(other.get_by_text("Belum ada tiket")).to_be_visible()
    assert "#" not in other.url
    other.get_by_role("link", name="Laporan mingguan").click()
    expect(other.locator(".file-title")).to_contain_text("Periode 3")
    other.get_by_test_id("source-toggle").click()
    expect(other.get_by_test_id("source-data")).to_contain_text("Maluku")
    expect(other.get_by_test_id("download-csv")).to_be_enabled()
    other.close()

    replay = browser.new_page()
    replay.goto(link)
    replay.get_by_test_id("join-accept").click()
    expect(replay.get_by_role("alert")).to_contain_text("sudah digunakan")
    replay.close()
    print("PASS shared application, private tickets, one-time invitation")


def developer_release(page, engine):
    get = page.get_by_test_id
    get("inbox-handoff").click()
    page.get_by_role("link", name="Setelah klik Kirim").click()
    expect(get("ticket-status")).to_have_text("Perlu pengembang")
    problem = get("problem-id").inner_text()
    result = release_confirmation(engine, problem, FIXED, "QA-172")
    assert result["verified"] and result["changed"] == 1
    get("refresh-ticket").click()
    expect(get("ticket-status")).to_have_text("Ditutup tim")
    expect(get("step-human")).to_be_visible()
    expect(get("step-verify").last).to_be_visible()
    audit(page, "closed")
    page.get_by_role("link", name="Buka aplikasi").click()
    prior = get("forms-confirmation").inner_text()
    assert "FM-" in prior
    expect(get("forms-submit")).to_have_count(0)
    get("forms-new").click()
    get("forms-topic").select_option("Templat dokumen")
    get("forms-submit").click()
    fresh = get("forms-confirmation").inner_text()
    assert fresh != prior and "FM-" in fresh
    audit(page, "confirmed", 390)


def run():
    errors = []
    with server() as (url, engine), sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_context().new_page()
            page.set_default_timeout(6000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.get_by_test_id("report-input").wait_for()
            test_mobile(page)
            forms(page)
            reports(page)
            intake(page)
            sharing(browser, page)
            developer_release(page, engine)
            assert not errors, errors
        except Exception:
            page.screenshot(path=OUTPUT / "failure.png")
            print(page.locator("body").inner_text()[:950], errors)
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    run()
