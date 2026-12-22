"""Record the guide's example screens in one new synthetic browser workspace."""

import argparse
import csv
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT
from scripts.browser_check import choose, layout, respond, submit
from scripts.deployed_check import SITE
from scripts.evaluate import save


def record(site, assets, logfile):
    assets.mkdir(parents=True, exist_ok=True)
    audit = {"site": site, "started": time.time(), "checks": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.25,
                                      locale="id-ID", timezone_id="Asia/Jakarta", reduced_motion="reduce")
        p = context.new_page()
        audit["browser"] = browser.version
        p.set_default_timeout(45000)

        def shot(name, full=False):
            layout(p)
            p.evaluate("document.fonts.ready")
            p.wait_for_timeout(250)
            p.screenshot(path=assets / f"{name}.png", full_page=full, animations="disabled", caret="hide")

        def check(label):
            audit["checks"].append(label)
            save(logfile, audit)
            print(label, flush=True)

        def page(ref):
            p.get_by_test_id("nav-app").click()
            p.get_by_test_id("item-"+ref).click()
            p.wait_for_url("**/#app/"+ref)
            p.wait_for_timeout(320)

        def confirm(state):
            expect(p.get_by_test_id("ticket-status")).to_have_attribute("data-status",state,timeout=95000)
            p.wait_for_timeout(300)
            layout(p)

        p.goto(site)
        p.get_by_test_id("context-report").wait_for()
        shot("campaign")
        p.get_by_test_id("profile-menu").click()
        p.get_by_test_id("profile-it_1").wait_for()
        shot("profiles")
        p.keyboard.press("Escape")
        p.get_by_test_id("context-report").click()
        p.get_by_test_id("report-input").fill("Kok laporannya nggak bisa diunduh ya?")
        shot("complaint")
        p.get_by_test_id("report-submit").click()
        confirm("CLOSED")
        shot("verified")
        p.get_by_test_id("open-result").click()
        expect(p.get_by_test_id("item-value")).to_have_text("Siap diunduh")
        with p.expect_download() as download:
            p.get_by_test_id("item-download").click()
        with Path(download.value.path()).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 7 and {r["Referensi"] for r in rows} == {"exp-2081"}
        assert [sum(int(r[k]) for r in rows) for k in ("Kunjungan", "Pesanan")] == [13900, 720]
        check("Marketing CSV opened, seven days, 13900 visits and 720 orders")

        choose(p, "operations_1")
        p.get_by_test_id("nav-report").click()
        p.get_by_test_id("report-input").wait_for()
        shot("portal")
        tid = submit(p, {"report":"Ini error, tolong benerin dong."}, "W08")
        confirm("NEEDS_INFO")
        shot("question")
        respond(p, "Pesanan NG-58291 masih belum dikirim di sini.")
        confirm("CLOSED")
        p.get_by_test_id("open-result").click()
        expect(p.get_by_test_id("item-value")).to_have_text("Dalam perjalanan")
        check(f"{tid} one plain-language reply, shipping state updated")
        page("ng-58387")
        bug = submit(p, {"report":"Kok masih yang lama ya?"}, "W02")
        confirm("ESCALATED")
        expect(p.get_by_text("Tim penerima · Pengembang Niaga",exact=False)).to_be_visible()
        check(f"{bug} developer handoff")

        choose(p, "hr_1")
        page("loc-142")
        directory = submit(p, {"report":"Kok masih yang lama ya?"}, "W03")
        confirm("ESCALATED")
        shot("directory")
        check(f"{directory} employee directory kept read-only")

        p.set_viewport_size({"width":390,"height":844})
        choose(p, "customer_1")
        page("pay-58113")
        shot("customer", full=True)
        payment = submit(p, {"report":"Di HP tombol bayarnya ketutup."}, "W09")
        confirm("ESCALATED")
        check(f"{payment} mobile checkout incident stays open")

        p.set_viewport_size({"width":1440,"height":900})
        choose(p, "it_1")
        p.get_by_test_id("ticket-"+payment).wait_for()
        shot("queue", full=True)
        p.get_by_test_id("ticket-"+payment).click()
        p.get_by_test_id("claim").click()
        p.get_by_test_id("assign").wait_for()
        assert p.get_by_test_id("repair").count() == 0
        shot("staff", full=True)
        p.get_by_test_id("note-input").fill("Catatan uji internal, periksa posisi tombol di layar kecil.")
        p.get_by_test_id("note-submit").click()
        expect(p.get_by_test_id("note-input")).to_have_value("")
        choose(p, "customer_1")
        p.get_by_test_id("nav-tickets").click()
        p.get_by_test_id("ticket-"+payment).click()
        confirm("ESCALATED")
        assert "Catatan uji internal" not in p.locator("body").inner_text()
        check("IT claim and internal note hidden from customer")
        choose(p, "dev_niaga")
        p.get_by_test_id("ticket-"+bug).click()
        p.get_by_test_id("evidence").wait_for()
        shot("developer", full=True)
        check("Assigned developer can read reproduction evidence")
        browser.close()
    audit["finished"] = time.time()
    save(logfile, audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--paid", action="store_true")
    parser.add_argument("--site", default=SITE)
    args = parser.parse_args()
    if not args.paid:
        parser.error("The deployed application uses metered inference. Use --paid to run it.")
    record(args.site, ROOT/"docs/assets", ROOT/"reports/guide.json")
