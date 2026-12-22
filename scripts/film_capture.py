"""Record new synthetic incidents through the deployed browser UI for the demo edit."""

import base64
import json
import os
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT
from scripts.browser_check import choose
from scripts.deployed_check import SITE

OUT = ROOT/"video/assets/footage"
CAPTURE = ROOT/".local"/"capture"
URL = os.getenv("TARA_FILM_URL", SITE)
OUT.mkdir(exist_ok=True, parents=True)
CAPTURE.mkdir(exist_ok=True, parents=True)


def main():
    meta = {"site":URL, "starts":time.time(), "markers":{}, "frames":[], "clicks":{}}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--font-render-hinting=none"])
        ctx=browser.new_context(viewport={"width":1440,"height":900},device_scale_factor=1.5,
                                locale="id-ID",timezone_id="Asia/Jakarta")
        p=ctx.new_page()
        p.set_default_timeout(50000)
        p.goto(URL, wait_until="domcontentloaded")
        p.get_by_test_id("context-report").wait_for()
        p.evaluate("document.fonts.ready")
        p.wait_for_timeout(650)
        start=time.time()

        def marker(name):
            meta["markers"][name]=round(time.time()-start,3)
            print(name, meta["markers"][name], flush=True)

        def photo(name, locator=None):
            if locator is not None:
                locator.screenshot(path=OUT/(name+".png"))
            else:
                p.screenshot(path=OUT/(name+".png"))
            marker(name)

        def click(testid, name):
            el=p.get_by_test_id(testid)
            box=el.bounding_box()
            meta["clicks"][name]=[round(box["x"]+box["width"]*0.59), round(box["y"]+box["height"]*0.55)]
            marker(name)
            el.click()

        def frame(event):
            filename=f'frame{len(meta["frames"]):05}.png'
            (CAPTURE/filename).write_bytes(base64.b64decode(event["data"]))
            meta["frames"].append([filename,round(event["metadata"]["timestamp"]-start,4)])
            cdp.send("Page.screencastFrameAck",{"sessionId":event["sessionId"]})

        cdp=ctx.new_cdp_session(p)
        cdp.on("Page.screencastFrame",frame)
        cdp.send("Page.startScreencast", {"format":"png","everyNthFrame":1,"maxWidth":2160,"maxHeight":1350})
        try:
            photo("campaign")
            with p.expect_response(lambda r:r.url.endswith("/exp-2081/output")) as failed:
                click("item-download","attempt")
            assert failed.value.status==409
            p.wait_for_timeout(600)
            photo("failed")
            click("context-report","open-dialog")
            p.get_by_test_id("report-input").wait_for()
            p.wait_for_timeout(400)
            photo("form")
            marker("typing")
            p.get_by_test_id("report-input").press_sequentially("Kok laporannya nggak bisa diunduh ya?",delay=66)
            marker("typed")
            p.wait_for_timeout(320)
            photo("complaint")
            with p.expect_response(lambda r:r.url.endswith("/api/tickets") and r.request.method=="POST") as sent:
                click("report-submit","send")
            assert sent.value.status==202
            ticket=sent.value.json()["id"]
            p.get_by_test_id("ticket-status").wait_for()
            marker("received")
            expect(p.get_by_test_id("ticket-status")).to_have_attribute("data-status","DIAGNOSING",timeout=18000)
            marker("diagnosis")
            p.wait_for_timeout(700)
            photo("checking")
            expect(p.get_by_test_id("ticket-status")).to_have_attribute("data-status","CLOSED",timeout=75000)
            marker("closed")
            p.wait_for_timeout(1050)
            photo("verified")
            click("open-result","back")
            expect(p.get_by_test_id("item-value")).to_have_text("Siap diunduh",timeout=15000)
            p.wait_for_timeout(450)
            photo("available")
            with p.expect_download() as download:
                click("item-download","get-file")
            download.value.save_as(OUT/"report.csv")
            assert len((OUT/"report.csv").read_text(encoding="utf-8-sig").strip().splitlines())==8
            marker("file")
            p.wait_for_timeout(600)
            cdp.send("Page.stopScreencast")
            choose(p,"it_1")
            p.get_by_test_id("ticket-"+ticket).click()
            p.get_by_test_id("evidence").wait_for()
            p.wait_for_timeout(300)
            photo("support")
            photo("checks",p.locator("section.evidence"))
            p.get_by_test_id("evidence").click()
            p.wait_for_timeout(350)
            photo("comparison",p.locator(".comparison"))
            choose(p,"operations_1")
            for title,ref,status in [("refresh","ng-58291","CLOSED"), ("bug","ng-58387","ESCALATED"),
                                     ("directory","loc-142","ESCALATED")]:
                if title=="directory":
                    choose(p,"hr_1")
                p.get_by_test_id("nav-app").click()
                p.get_by_test_id("item-"+ref).click()
                p.wait_for_url("**/#app/"+ref)
                p.wait_for_timeout(340)
                photo(title+"-before")
                p.get_by_test_id("context-report").click()
                p.get_by_test_id("report-input").fill("Kok masih yang lama ya?")
                p.wait_for_timeout(250)
                photo(title+"-form")
                p.get_by_test_id("report-submit").click()
                expect(p.get_by_test_id("ticket-status")).to_have_attribute("data-status",status,timeout=60000)
                p.wait_for_timeout(1050)
                photo(title+"-ticket")
                if title=="refresh":
                    p.get_by_test_id("open-result").click()
                    expect(p.get_by_test_id("item-value")).to_have_text("Dalam perjalanan")
                    photo("refresh-after")
            choose(p, "dev_niaga")
            p.locator(".ticket-line").first.wait_for()
            p.wait_for_timeout(200)
            photo("developer")
            p.locator(".ticket-line").first.click()
            p.get_by_test_id("evidence").wait_for()
            p.wait_for_timeout(280)
            photo("bug-checks",p.locator("section.evidence"))
            choose(p, "it_1")
            expect(p.locator(".ticket-line")).to_have_count(4)
            photo("queue")
            meta["completed"]=True
        finally:
            (CAPTURE/"markers.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
            print(len(meta["frames"]), "recorded frames",flush=True)
            ctx.close()
            browser.close()


if __name__=="__main__":
    main()
