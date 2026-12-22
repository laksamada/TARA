"""Exercise the private demo space on a deployment and check the same records after restart."""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import httpx

from backend.config import ROOT
from scripts.evaluate import save

SITE = "https://tara-production-8d7b1953.up.railway.app"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--after-restart", action="store_true")
    p.add_argument("--boundary", choices=["read-only", "enabled"])
    p.add_argument("--site", default=SITE)
    p.add_argument("--output", type=str, default="railway")
    args = p.parse_args()
    assert args.site.startswith("https://")
    session = ROOT/".local"/(args.output+"-demo-cookie")
    evidence = ROOT/"reports"/(args.output + ("-"+args.boundary if args.boundary else "") + ".json")
    with httpx.Client(base_url=args.site, timeout=40) as client:
        def persona(actor):
            data = client.post("/api/session", json={"actor":actor}).raise_for_status().json()
            return {"Authorization":"Bearer "+data["token"]}

        def create(actor, ref, msg, connection=client):
            result = connection.post("/api/tickets", json={"ref":ref, "message":msg},
                                 headers={**actor, "Idempotency-Key":uuid4().hex})
            assert result.status_code == 202, result.status_code
            return result.json()["id"]

        def monitor(actor, tid):
            deadline = time.monotonic()+180
            while time.monotonic() < deadline:
                result = client.get("/api/tickets/"+tid, headers=actor).raise_for_status().json()
                if result["status"] in {"CLOSED","ESCALATED","NEEDS_INFO"}:
                    return result
                time.sleep(1.2)
            raise TimeoutError(tid)

        health = client.get("/api/health").raise_for_status().json()
        assert health == dict(status="ok", simulation=True, provider="openrouter",
                              writes=args.boundary != "read-only"), health
        if args.boundary:
            result = {"host":args.site, "started":time.time(), "health":health, "tickets":[]}
            naya, ops, it = persona("marketing_1"), persona("operations_1"), persona("it_1")
            cases = [
                (naya, "exp-2081", "Unduhannya gagal, jangan diulang.", "UNSUPPORTED_ACTION"),
                (naya, "exp-2081", "Laporan minggu lalu kok ga bisa diunduh?", "INSUFFICIENT_EVIDENCE"),
                (ops, "ng-58291", "Alamat pengiriman kok masih yang lama?", "INSUFFICIENT_EVIDENCE"),
                (ops, "ng-58387", "Kok lupa kata sandi ya?", "INSUFFICIENT_EVIDENCE"),
            ]
            if args.boundary == "read-only":
                cases.append((naya, "exp-2081", "Kok laporannya nggak bisa diunduh ya?", "WRITE_DISABLED"))
            for actor, ref, message, expected in cases:
                tid = create(actor, ref, message)
                detail = monitor(it, tid)
                info = detail["staff"]
                record = {"ref":ref, "message":message, "expected":expected, "reason":info["reason"],
                          "status":detail["status"], "team":detail["team"], "model":info["model"],
                          "model_calls":info["llm_calls"], "write_requests":info["write_attempts"]}
                result["tickets"].append(record)
                save(evidence, result)
                assert (detail["status"], detail["team"]) == ("ESCALATED", "it"), record
                assert info["write_attempts"] == 0 and not info["operation_id"], record
                assert info["reason"] == expected, record
                taken = client.post("/api/tickets/"+tid+"/claim", headers=it,
                                    json={"version":detail["version"]}).raise_for_status().json()
                assert not taken["staff"]["can_repair"]
                record["manual_repair_allowed"] = taken["staff"]["can_repair"]
                record["passed"] = True
                print(tid, expected, "no change", flush=True)
            assert client.get("/api/items/exp-2081/output", headers=naya).status_code == 409
            result["finished"] = time.time()
            save(evidence, result)
            return
        if args.after_restart:
            import json
            result = json.loads(evidence.read_text())
            client.cookies.set("tara_space",session.read_text().strip(),domain=httpx.URL(args.site).host)
            it = persona("it_1")
            current = client.get("/api/tickets",headers=it).raise_for_status().json()
            old = [(r["id"],r["status"],r["operation_id"]) for r in result["tickets"]]
            new = [(r["id"],r["status"],r["staff"]["operation_id"]) for r in current]
            assert sorted(old) == sorted(new)
            download = client.get("/api/items/exp-2081/output",headers=persona("marketing_1"))
            assert download.status_code == 200 and len(download.text.splitlines()) > 1
            result["restored"] = time.time()
            save(evidence,result)
            print("Persistent ticket histories and export confirmed after deployment restart.")
            return
        result = {"host":args.site, "started":time.time(), "health":health, "tickets":[]}
        naya = persona("marketing_1")
        session.parent.mkdir(exist_ok=True, parents=True)
        session.write_text(client.cookies["tara_space"])
        other = persona("marketing_2")
        ops = persona("operations_1")
        hr = persona("hr_1")
        it = persona("it_1")
        assert client.get("/api/items/exp-2081/output", headers=naya).status_code == 409
        ready = Barrier(2, timeout=45)

        def concurrent_report(actor, message):
            # A cold connection can take longer than the entire first recovery.
            with httpx.Client(base_url=args.site, cookies=client.cookies, timeout=40) as browser:
                browser.get("/api/session", headers=actor).raise_for_status()
                ready.wait()
                return create(actor, "exp-2081", message, browser)

        with ThreadPoolExecutor(2) as pool:
            group = [pool.submit(concurrent_report,naya,"Kok laporannya nggak bisa diunduh ya?"),
                     pool.submit(concurrent_report,other,"Aku juga nggak bisa ambil laporan yang buat rapat.")]
            shared = [f.result() for f in group]
        scenarios = [(tid, "CLOSED", None) for tid in shared]
        scenarios.extend([
            (create(ops, "ng-58378", "Kok masih tertulis belum dikirim?"), "ESCALATED", "it"),
            (create(ops, "ng-58291", "Kok masih yang lama ya?"), "CLOSED", None),
            (create(ops, "ng-58387", "Kok masih yang lama ya?"), "ESCALATED", "dev_niaga"),
            (create(hr, "loc-142", "Kok masih yang lama ya?"), "ESCALATED", "it"),
            (create(hr, "leave-confirm", "Pas mau kirim malah putih semua layarnya."), "ESCALATED", "dev_people"),
        ])
        assert client.get("/api/tickets/"+shared[1], headers=naya).status_code == 404
        print("Seven reports submitted in one isolated space. Reporter privacy checked.", flush=True)
        for tid, state, team in scenarios:
            t = monitor(it, tid)
            info = t["staff"]
            row = {"id":t["id"], "ref":t["ref"], "status":t["status"], "team":t["team"],
                   "created_at": t["created_at"], "closed_at": t["closed_at"],
                   "transitions": [[e["status"], e["at"]] for e in t["events"]],
                   **{k:info[k] for k in ["write_attempts","operation_id","functional_check",
                                           "llm_calls","reason","verify_attempts"]}}
            row["passed"] = t["status"] == state and t["team"] == team
            result["tickets"].append(row)
            save(evidence,result)
            print(tid, t["ref"], t["status"], t["team"], info["reason"], row["passed"], flush=True)
            if state == "ESCALATED":
                assert t["status"] != "CLOSED"
            if state == "CLOSED" and t["status"] == state:
                assert info["functional_check"] == "PASS"
        rows = result["tickets"]
        assert rows[0]["operation_id"] and rows[0]["operation_id"] == rows[1]["operation_id"]
        assert rows[0]["write_attempts"] + rows[1]["write_attempts"] == 1
        assert rows[2]["functional_check"] == "FAIL" and rows[2]["verify_attempts"] == 3
        assert rows[5]["reason"] == "WRITE_DENIED" and all(r["write_attempts"]==0 for r in rows[4:])
        assert all(r["passed"] for r in rows)
        for actor, expected in (("dev_niaga", "ng-58387"), ("dev_people", "leave-confirm")):
            visible = client.get("/api/tickets", headers=persona(actor)).raise_for_status().json()
            assert [t["ref"] for t in visible] == [expected]
        export = client.get("/api/items/exp-2081/output",headers=naya).raise_for_status()
        assert len(export.text.splitlines()) > 1
        result["finished"] = time.time()
        save(evidence, result)
        print("Shared recovery, handoffs, failed verification, CSV contents and developer scope OK.")


if __name__ == "__main__":
    main()
