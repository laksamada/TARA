"""Replay ordinary reports through the exported UI. No test routes are added to the service."""

import argparse
import json
import os
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT
from backend.store import connect
from scripts.evaluate import save
from tests.scenarios import CASES, REPORTS, SUCCESS, build, check, drain

if (ROOT/".local/browsers").is_dir():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT/".local/browsers"))


@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        addr = "http://127.0.0.1:" + str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        for _ in range(150):
            if server.started:
                break
            time.sleep(0.02)
        assert server.started
        try:
            yield addr
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def choose(p, actor):
    p.get_by_test_id("profile-menu").click()
    p.get_by_test_id("profile-" + actor).click()
    p.get_by_test_id("profile-" + actor).wait_for(state="hidden")


def layout(p):
    width, client = p.evaluate("() => [document.documentElement.scrollWidth,document.documentElement.clientWidth]")
    assert width <= client+1, (width,client)


def submit(p, row, case):
    standalone = case in {"A01", "A04", "C01", "W05", "W07", "W08"}
    p.get_by_test_id("nav-report" if standalone else "context-report").click()
    p.get_by_test_id("report-input").fill(row["report"])
    layout(p)
    with p.expect_response(lambda r: r.url.endswith("/api/tickets") and r.request.method == "POST") as sent:
        p.get_by_test_id("report-submit").click()
    assert sent.value.status == 202
    fields = sent.value.request.post_data_json
    assert set(fields) <= {"message","ref","site"} and fields["message"] == row["report"]
    ticket = sent.value.json()
    assert "staff" not in ticket
    p.wait_for_url("**/#tiket/" + ticket["id"])
    return ticket["id"]


def respond(p, answer):
    p.get_by_test_id("reply-input").fill(answer)
    with p.expect_response(lambda r: r.url.endswith("/reply")) as sent:
        p.get_by_test_id("reply-submit").click()
    assert sent.value.status == 200


def expect_state(p, state):
    expect(p.get_by_test_id("ticket-status")).to_have_attribute("data-status", state, timeout=8000)
    layout(p)


def report_case(browser, case, index, manual=False):
    errors = []
    width = 390 if (index % 2 and not manual) else 1440
    with tempfile.TemporaryDirectory() as directory:
        app, svc, clock = build(Path(directory), case)
        assert (svc.settings.web/"index.html").exists(), "Build web/ first"
        with serve(app) as addr:
            context = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce")
            context.on("weberror", lambda event: errors.append(str(event.error)[:200]))
            try:
                pages = []
                for row in (r for r in REPORTS if r["case_id"] == case):
                    p = context.new_page()
                    p.set_default_timeout(7000)
                    p.goto(addr)
                    if row["session"] != "marketing_1":
                        choose(p, row["session"])
                    tid = submit(p, row, case)
                    pages.append((p, tid, row["reply"]))
                with connect(svc.store.path) as db:
                    spaces = db.execute("SELECT id FROM workspaces").fetchall()
                assert len(spaces) == 1
                space = spaces[0]["id"]
                start = time.perf_counter()
                if manual:
                    if pages[0][2]:
                        drain(svc, clock)
                        respond(p, pages[0][2])
                    if not svc.store.get(space, tid).ref:
                        # An independent report without a page goes through the normal read-only checks.
                        svc.worker.settings = type(svc.settings)(svc.settings.tickets, svc.settings.application,
                                                                 svc.settings.ledger, writes=False, step_delay=0)
                        drain(svc, clock)
                        svc.worker.settings = svc.settings
                    choose(p, "it_1")
                    p.get_by_test_id("ticket-"+tid).wait_for()
                    active = time.perf_counter()
                    p.get_by_test_id("ticket-"+tid).click()
                    p.get_by_test_id("claim").click()
                    p.get_by_test_id("repair").click()
                    p.get_by_test_id("repair-submit").click()
                    expect_state(p, "EXECUTING")
                    active_time = time.perf_counter()-active
                    drain(svc, clock, case)
                    expect_state(p, "CLOSED")
                    info = svc.store.get(space, tid)
                    assert info.resolution_mode == "MANUAL" and info.functional_check == "PASS"
                    assert info.owner == "it_1" and info.write_attempts == 1
                    return {"case":case, "mode":"manual", "operator_actions":4,
                            "active_script_seconds":round(active_time,3), "elapsed_seconds":round(time.perf_counter()-start,3)}
                drain(svc, clock, "" if case == "W08" else case)
                for page, tid, reply in pages:
                    if reply or case == "W08":
                        expect_state(page, "NEEDS_INFO")
                        if reply:
                            respond(page, reply)
                        drain(svc, clock, case)
                    page.reload()
                    expect_state(page, "CLOSED" if case in SUCCESS else "ESCALATED")
                    assert not page.get_by_test_id("claim").count()
                    if case in SUCCESS:
                        page.get_by_test_id("open-result").click()
                        t = svc.store.get(space, tid)
                        if t.procedure == "RETRY_JOB":
                            with page.expect_download() as file:
                                page.get_by_test_id("item-download").click()
                            assert len(file.value.path().read_text(encoding="utf-8-sig").splitlines()) >= 2
                        else:
                            expect(page.get_by_test_id("item-value")).to_have_text(t.before["source_value"])
                    page.get_by_test_id("nav-tickets").click()
                    page.get_by_test_id("ticket-"+tid).wait_for()
                    assert page.locator('[data-testid^="ticket-"]').count() == 1
                runtime = round(time.perf_counter()-start,3)
                choose(p, "it_1")
                for _, ticket_id, _ in pages:
                    p.get_by_test_id("ticket-"+ticket_id).wait_for()
                p.get_by_test_id("ticket-"+tid).click()
                t = svc.store.get(space, tid)
                expect_state(p, t.status)
                if t.before:
                    p.get_by_test_id("evidence").click()
                    layout(p)
                if t.team in {"dev_people","dev_niaga"}:
                    choose(p, t.team)
                    p.get_by_test_id("ticket-"+tid).click()
                    p.get_by_test_id("claim").wait_for()
                assert not errors, errors
                record = check(svc, space, case, svc.store.list(space))
                assert record["passed"], record
                return dict(record, width=width, mode="assisted", elapsed_seconds=runtime,
                            operator_actions=0 if case in SUCCESS else None,
                            active_script_seconds=0 if case in SUCCESS else None)
            except Exception:
                path = ROOT/".local"/("browser-failure-"+case+".png")
                path.parent.mkdir(exist_ok=True)
                if context.pages:
                    context.pages[-1].screenshot(path=str(path))
                raise
            finally:
                context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dest = args.output or ROOT / "reports" / ("manual.json" if args.manual else "browser.json")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        report = {"chromium":browser.version, "provider":"mock", "clock":"controlled",
                  "started":time.time(), "rows":[]}
        for n, case in enumerate(args.cases):
            if args.manual and case[0] not in "AB":
                continue
            row = report_case(browser, case, n, manual=args.manual)
            print(case, row.get("status","CLOSED"), row["elapsed_seconds"], flush=True)
            report["rows"].append(row)
            save(dest, report)
        browser.close()
    report["finished"] = time.time()
    save(dest, report)


if __name__ == "__main__":
    main()
