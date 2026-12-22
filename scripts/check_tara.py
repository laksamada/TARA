"""Replay everyday reports against independent private workspaces and compare the outcomes."""
import argparse
import asyncio
import csv
import io
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx

from backend.config import ROOT
from backend.gateway import Gateway
from shop.main import create_app, service_config, settings_for
from workapps.storage import connect


class Browser:
    def __init__(self, app):
        self.app = app
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test/api/tara/")
        self.csrf = self.call("GET", "session").json()["csrf"]

    def call(self, method, path, body=None, *, status=200, headers=None):
        response = asyncio.run(self.client.request(method, path, json=body, headers={
            "X-CSRF-Token": getattr(self, "csrf", ""), **(headers or {})}))
        if status is not None:
            assert response.status_code == status, (method, path, status, response.status_code, response.text[:150])
        return response

    def form(self, topic="Panduan merek", status=500):
        return self.call("POST", "projects/forms", {"topic": topic}, status=status).json()["reference"]

    def report(self, project, message, reference=None, *, status=200, nonce=None):
        return self.call("POST", "tickets", {"project": project, "message": message, "reference": reference,
                                             "request_id": nonce or str(uuid4())}, status=status)

    def result(self, key):
        return self.call("GET", "tickets/" + key).json()

    def close(self):
        asyncio.run(self.client.aclose())


def run(root, live, outfile):
    cases = json.loads((ROOT / "eval/tara-v3.json").read_text(encoding="utf8"))
    gateway = None
    if live:
        data, env = service_config()
        gateway = Gateway(settings_for(data, dict(env, MODEL_PROVIDER="openrouter")))
        for attempt in range(3):
            try:
                route = gateway.check_route()
                break
            except (httpx.ConnectTimeout, httpx.ConnectError):
                if attempt == 2:
                    raise SystemExit("Route unavailable before evaluation")
                print("Retrying read-only provider preflight", flush=True)
        earlier = gateway.usage("tara")
    result = dict(started=datetime.now(timezone.utc).isoformat(),
                  provider=route["model"] if live else "deterministic", cases=[])
    for index, (project, setup, text, expected) in enumerate(cases, 1):
        app = create_app(root / str(index), background=False, env={"WRITE_ENABLED": "true"}, gateway=gateway)
        engine, browser = app.state.tara, Browser(app)
        reference = None
        if setup != "none":
            reference = browser.form("", 422) if setup == "empty" else browser.form()
        response = browser.report(project, text, reference, status=None)
        item = response.json()
        proof = {}
        if response.status_code == 422:
            actual = ("clarify" if item["clarification"] else "outside") if "clarification" in item else "invalid"
            assert not engine.process_one() and not browser.call("GET", "tickets").json()
        else:
            assert response.status_code == 200
            assert engine.process_one()
            ticket = browser.result(item["id"])
            actual = ticket["status"]
            proof["steps"] = [s["kind"] for s in ticket["steps"]]
            if actual == "resolved":
                assert ticket["verified"] and ticket["outcome"] == "code_fix"
                downloads = []
                for _ in range(3):
                    payload = browser.call("GET", "projects/reports/file").content.decode("utf-8-sig")
                    rows = list(csv.reader(io.StringIO(payload, newline=""), strict=True))
                    assert len(rows) == 8 and all(len(row) == 3 for row in rows)
                    assert "," in rows[2][0] and '"' in rows[3][0]
                    downloads.append(payload)
                    browser.call("POST", "projects/reports/generate", {})
                assert len(set(downloads)) == 3
                proof["distinct_csv_checked"] = 3
            if actual == "developer":
                assert not ticket["verified"] and len(ticket["handoff"]) >= 3 and ticket["problem_id"]
            if actual == "explained":
                assert not ticket["verified"] and not ticket["problem_id"]
        with connect(engine.projects["reports"].path) as db:
            changes = db.execute("SELECT count(*) FROM reports WHERE operation IS NOT NULL").fetchone()[0]
        assert not changes or expected == "resolved"
        with connect(engine.projects["forms"].path) as db:
            submitted = db.execute("SELECT count(*) FROM submissions").fetchone()[0]
            assert submitted == int(setup == "saved")
        browser.close()
        result["cases"].append(dict(index=index, project=project, text=text, expected=expected, actual=actual,
                                    passed=expected == actual, changes=changes, **proof))
        print(index, expected, actual, flush=True)
    result.update(total=len(cases), passed=sum(r["passed"] for r in result["cases"]),
                  finished=datetime.now(timezone.utc).isoformat())
    if live:
        after = gateway.usage("tara")
        result["usage"] = {k: after[k]-v for k,v in earlier.items()}
        result["route"] = route["tag"]
    outfile.parent.mkdir(exist_ok=True, parents=True)
    outfile.write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf8")
    print(result["passed"], "/", result["total"], result.get("usage", ""))
    return result["passed"] == result["total"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Choose a new path to preserve the previous evaluation.")
    with tempfile.TemporaryDirectory() as root:
        if not run(Path(root), args.live, args.output):
            raise SystemExit(1)
