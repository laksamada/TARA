"""Exercise the live, isolated demo with two new accounts. No tenant or cookie secrets leave the browser."""
import argparse
import csv
import hashlib
import io
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT
from workapps.reports import HEADER, records

BASE = "https://tara-production-8d7b1953.up.railway.app"
HOME = BASE + "/tara/"
if (ROOT/".local/browsers").is_dir():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT/".local/browsers"))


def capture(p, name, folder):
    p.evaluate("document.fonts.ready")
    p.wait_for_timeout(450)
    p.screenshot(path=folder/(name+".png"), full_page=True)


def compose(p, app, text):
    g = p.get_by_test_id
    expect(g("report-project")).to_have_value(app)
    g("report-input").fill(text)


def send(p):
    with p.expect_response(lambda r: r.request.method=="POST" and r.url.endswith("/api/tara/tickets")) as submitted:
        p.get_by_test_id("report-submit").click()
    assert submitted.value.status == 200, submitted.value.status
    return submitted.value.json()["id"]


def inspect_ticket(p, key, status):
    end = time.monotonic()+74
    while True:
        r = p.request.get(BASE+"/api/tara/tickets/"+key)
        assert r.status == 200, r.status
        t = r.json()
        if t["status"] not in ("queued","investigating","verifying"):
            break
        if time.monotonic() > end:
            raise TimeoutError("ticket did not leave pending state")
        p.wait_for_timeout(1200)
    print(key, t["status"], t["problem_id"], [s["kind"] for s in t["steps"]], flush=True)
    assert t["status"] == status, t["answer"]
    label = {"resolved":"Terverifikasi","developer":"Perlu pengembang","it":"Perlu tim IT","explained":"Dijelaskan"}[status]
    expect(p.get_by_test_id("ticket-status")).to_have_text(label, timeout=15000)
    return t


def fetch_report(p, period, expected=None):
    g = p.get_by_test_id
    expect(g("download-csv")).to_be_enabled()
    with p.expect_download() as dl:
        g("download-csv").click()
    data = dl.value.path().read_bytes()
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))
    assert rows == [HEADER, *(records(period) if expected is None else expected)]
    return dict(period=period, rows=len(rows)-1, fields=len(rows[0]), digest=hashlib.sha256(data).hexdigest())


def run(browser, out):
    def new():
        return browser.new_page(viewport={"width":1440,"height":900}, device_scale_factor=1.5,
                                timezone_id="Asia/Jakarta", locale="id-ID")
    p, q = new(), new()
    g = p.get_by_test_id
    response = p.goto(HOME)
    assert response.ok and response.headers.get("content-security-policy")
    expect(g("report-input")).to_be_visible()
    capture(p,"portal",out)
    p.evaluate("() => Object.defineProperty(navigator, 'clipboard', {value: {writeText: async () => {}}})")
    g("invite-open").click()
    g("invite-copy").click()
    link = g("invite-link").input_value()
    assert link.startswith(HOME+"#gabung/")
    p.keyboard.press("Escape")
    q.goto(link)
    q.get_by_test_id("join-accept").click()
    expect(q.get_by_test_id("report-input")).to_be_visible()
    for page, text in [(p,"Tara, kok laporannya nggak bisa diunduh?"), (q,"Unduhannya error terus.")]:
        pick = page.get_by_test_id
        pick("app-reports").click()
        expect(pick("download-csv")).to_be_disabled()
        pick("report-current").click()
        compose(page,"reports",text)
    capture(p,"question",out)
    a = send(p)
    b = send(q)
    left = inspect_ticket(p,a,"resolved")
    right = inspect_ticket(q,b,"resolved")
    assert left["problem_id"] and left["problem_id"] == right["problem_id"]
    assert left["verified"] and right["verified"] and a != b
    assert sum(s["kind"] == "action" for t in [left,right] for s in t["steps"]) == 1
    for page, key in [(p,b),(q,a)]:
        assert page.request.get(BASE+"/api/tara/tickets/"+key).status == 404
    capture(p,"fixed",out)
    p.get_by_role("link",name="Buka aplikasi").click()
    first = fetch_report(p,1)
    q.get_by_role("link",name="Buka aplikasi").click()
    q.get_by_test_id("generate-report").click()
    expect(q.locator(".file-title")).to_contain_text("Periode 2", timeout=10000)
    second = fetch_report(q,2)
    assert first["digest"] != second["digest"]
    capture(q,"fresh",out)
    p.reload()
    expect(p.locator(".file-title")).to_contain_text("Periode 2", timeout=10000)
    assert fetch_report(p,2) == second
    custom = ['Festival "Sore", Palu\nSesi B', "373", "51"]
    g("custom-toggle").click()
    for field, value in zip(("name","visits","signups"), custom, strict=True):
        p.locator(f'.campaign-form [name="{field}"]').fill(value)
    g("generate-custom").click()
    expect(p.locator(".file-title")).to_contain_text("Periode 3", timeout=15000)
    expect(g("source-data").locator("tbody tr")).to_have_count(1)
    third = fetch_report(p, 3, [custom])
    capture(p, "custom", out)
    stale = q.request.get(BASE+"/api/tara/projects/reports/file?period=2")
    assert stale.status == 409
    q.reload()
    expect(q.locator(".file-title")).to_contain_text("Periode 3", timeout=10000)
    assert fetch_report(q,3,[custom]) == third
    assert len(q.request.get(BASE+"/api/tara/tickets").json()) == 1
    g("app-forms").click()
    g("forms-submit").click()
    expect(g("forms-error")).to_contain_text("Pilih dokumen")
    g("report-current").click()
    compose(p,"forms","Kenapa nggak bisa kirim?")
    empty = inspect_ticket(p,send(p),"explained")
    assert not empty["verified"]
    g("app-forms").click()
    g("forms-topic").select_option("Panduan merek")
    g("forms-submit").click()
    expect(g("forms-error")).to_contain_text("Halaman konfirmasi")
    capture(p,"error",out)
    g("report-current").click()
    compose(p,"forms","Habis klik Kirim, kok muncul error?")
    defect = inspect_ticket(p,send(p),"developer")
    assert not defect["verified"] and len(defect["handoff"]) == 4 and defect["jira_key"] is None
    expect(g("step-code").locator(".marked")).to_contain_text('result["ticket_id"]')
    capture(p,"developer",out)
    g("compose").click()
    g("report-project").select_option("other")
    for text in ("Kenapa omzet turun?", "Angkanya beda, ya?"):
        compose(p,"other",text)
        with p.expect_response(lambda r: r.request.method=="POST" and r.url.endswith("/api/tara/tickets")) as res:
            g("report-submit").click()
        assert res.value.status == 422
        expect(g("report-guidance")).to_be_visible()
    compose(p,"other","Web kantor nggak bisa dibuka.")
    unknown = inspect_ticket(p,send(p),"it")
    p.reload()
    expect(g("ticket-status")).to_have_text("Perlu tim IT")
    g("inbox-all").click()
    expect(p.locator(".ticket-list > li")).to_have_count(4)
    capture(p,"inbox",out)
    assert len(q.request.get(BASE+"/api/tara/tickets").json()) == 1
    return {"site":HOME, "date":datetime.now(timezone.utc).isoformat(),
            "browser":browser.version, "participants":2,"reports":[left,right,empty,defect,unknown],
            "exports":[first,second,third], "custom_row":custom, "stale_download":stale.status,
             "private_cross_access":[404,404], "out_of_scope":[422,422],
            "shared_activations":1, "reloaded":True}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live",action="store_true",required=True)
    ap.add_argument("--output",type=Path,required=True)
    args = ap.parse_args()
    if args.output.exists():
        raise SystemExit("Preserve previous results, pick a new path.")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    out = ROOT/".local"/"tara-railway"
    out.mkdir(exist_ok=True,parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        record = run(browser,out)
        browser.close()
    args.output.write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Verified two live reporters, three periods, a custom row and a rejected stale download.")
