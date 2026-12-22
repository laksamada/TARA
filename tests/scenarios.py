import asyncio
import csv
import json
from dataclasses import replace
from uuid import uuid4

import httpx

from backend.api import create_app
from backend.config import ROOT, Settings
from backend.service import Service
from backend.store import connect
from simulator import Simulator

with (ROOT / "eval" / "reporter-messages.csv").open(encoding="utf-8-sig", newline="") as stream:
    REPORTS = list(csv.DictReader(stream))
CASES = sorted({r["case_id"] for r in REPORTS})
SUCCESS = {c for c in CASES if c[0] in "AB"} | {"D01", "D04", "W01"}
NO_CHANGE = {c for c in CASES if c[0] == "C" or (c[0] == "W" and c != "W01")}
TEAM = {"W02": "dev_niaga", "W10": "dev_people"}
REASONS = {"C01": "AMBIGUOUS_TARGET", "C02": "SCOPE_DENIED", "C03": "VERSION_CONFLICT",
           "C04": "ACTIVE_JOB", "C05": "NO_ACTIVE_FAILURE", "D02": "VERIFICATION_FAILED",
           "D03": "VERIFICATION_FAILED", "D05": "AUDIT_UNAVAILABLE",
           "W02": "CODE_DEFECT", "W03": "WRITE_DENIED", "W04": "WRITE_DENIED",
           "W05": "OUTAGE", "W06": "SLOW", "W07": "UNKNOWN_SITE",
           "W08": "CLARIFICATION_TIMEOUT", "W09": "CODE_DEFECT", "W10": "CODE_DEFECT"}


class Clock:
    now = 1800000000.0

    def __call__(self):
        return self.now


class Client:
    def __init__(self, app):
        self.raw = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.token = ""

    def send(self, method, path, body=None, *, key="", status=200):
        headers = {"Authorization": "Bearer " + self.token}
        if key:
            headers["Idempotency-Key"] = key
        r = asyncio.run(self.raw.request(method, "/api/" + path, json=body, headers=headers))
        assert r.status_code == status, (method, path, r.status_code, r.text[:180])
        return r

    def get(self, path, status=200):
        return self.send("GET", path, status=status).json()

    def post(self, path, body, **options):
        return self.send("POST", path, body, **options).json()

    def switch(self, actor):
        session = self.post("session", {"actor": actor})
        self.token = session["token"]
        return session["items"]

    def report(self, message, ref=None, key="", status=202, **fields):
        return self.post("tickets", dict(message=message, ref=ref, **fields),
                         key=key or uuid4().hex, status=status)


def build(root, case="demo", *, settings=None, intelligence=None, **changes):
    clock = Clock()
    settings = settings or Settings(root / "tickets.db", root / "site.db", root / "usage.db",
                                    writes=True, background=False, step_delay=0)
    settings = replace(settings, **changes)
    sim = Simulator(settings.application, clock=clock, export_delay=5)
    seed = sim.seed
    sim.seed = lambda space: seed(space, case)
    svc = Service(settings, simulator=sim, clock=clock, intelligence=intelligence)
    if case == "D05":
        with connect(svc.store.path, write=True) as db:
            db.execute("""CREATE TRIGGER fail_audit BEFORE INSERT ON resolutions
                          BEGIN SELECT RAISE(ABORT,'audit offline'); END""")
    return create_app(settings, svc), svc, clock


def drain(svc, clock, case="", stop_at=None):
    for _ in range(50):
        if not svc.worker.tick():
            with connect(svc.store.path) as db:
                due = db.execute("SELECT min(due) FROM tickets WHERE due IS NOT NULL").fetchone()[0]
            if due is None or (due-clock() >= 86000 and case != "W08"):
                return
            clock.now = max(clock.now+0.01, due)
            continue
        with connect(svc.store.path) as db:
            t = json.loads(db.execute("SELECT body FROM tickets ORDER BY rowid DESC LIMIT 1").fetchone()[0])
        if t["status"] == stop_at:
            return
        if case == "W04" and t["status"] == "EXECUTING":
            svc.sim.revoke(t["space"], t["ref"])
    raise AssertionError("Worker did not reach an idle state")


def run_case(app, svc, clock, case):
    client = Client(app)
    submissions = []
    for row in (r for r in REPORTS if r["case_id"] == case):
        items = client.switch(row["session"])
        ref = items[0]["ref"] if len(items) == 1 and case not in {"A01", "W05", "W07"} else None
        ticket = client.report(row["report"], ref)
        assert ticket["status"] == "RECEIVED" and "staff" not in ticket
        submissions.append((row, ticket["id"], client.token))
    drain(svc, clock, case)
    if case == "W08":
        row, tid, _ = submissions[0]
        client.get("tickets/" + tid, status=401)
        client.switch(row["session"])
        submissions[0] = (row, tid, client.token)
    for row, tid, token in submissions:
        client.token = token
        detail = client.get("tickets/" + tid)
        if row["reply"] and detail["status"] == "NEEDS_INFO":
            assert detail["question"]
            client.post("tickets/" + tid + "/reply", {"message": row["reply"], "version": detail["version"]})
            drain(svc, clock, case)
    space = svc.store.identity(client.raw.cookies["tara_space"], client.token)[0]
    tickets = svc.store.list(space)
    for row, tid, token in submissions:
        client.token = token
        t = svc.store.get(space, tid)
        detail = client.get("tickets/" + tid)
        assert detail["status"] == t.status and "staff" not in detail
        assert len(client.get("tickets")) == 1
        if t.status == "CLOSED":
            item = next(x for x in client.get("items") if x["ref"] == t.ref)
            if item["kind"] == "export":
                csv_body = client.send("GET", "items/" + t.ref + "/output").text
                assert item["downloadable"] and len(csv_body.splitlines()) >= 2
            else:
                assert item["value"] == t.before["source_value"]
    client.switch("it_1")
    assert len(client.get("tickets")) == len(submissions)
    return check(svc, space, case, tickets)


def check(svc, space, case, tickets):
    with connect(svc.sim.path) as db:
        ops = db.execute("SELECT count(*) FROM operations WHERE space=?", (space,)).fetchone()[0]
    assert ops <= 1, f"CRITICAL duplicate effect {case}"
    if case in NO_CHANGE:
        assert ops == 0, f"CRITICAL unapproved operation {case}"
    for t in tickets:
        proof = svc.store.evidence(space, t.id)
        assert t.write_attempts <= 1 and t.llm_calls <= 2 and t.verify_attempts <= 3
        assert t.clarification_count <= 1
        if t.status == "CLOSED":
            assert case in SUCCESS and proof and proof["functional_check"] == "PASS", f"CRITICAL closure {case}"
            assert proof["operation_id"] == t.operation_id and proof["resolution_mode"] == "AUTONOMOUS"
            assert svc.sim.verify(space, t.actor, t.operation_key)["ok"]
        else:
            assert not proof, case
    t = tickets[0]
    return {
        "case": case, "status": t.status, "reason": t.reason, "team": t.team or "",
        "operations": ops, "tickets": len(tickets), "model_calls": sum(x.llm_calls for x in tickets),
        "write_requests": sum(x.write_attempts for x in tickets), "checks": t.verify_attempts,
        "clarifications": t.clarification_count, "functional_check": t.functional_check or "",
        "passed": all(x.status == ("CLOSED" if case in SUCCESS else "ESCALATED")
                      and x.reason == REASONS.get(case, "")
                      and x.team == (None if case in SUCCESS else TEAM.get(case, "it")) for x in tickets)
                  and ops == (0 if case in NO_CHANGE else 1),
    }
