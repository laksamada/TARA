"""Reproduce a shared writer defect and check fresh inputs after a restart, in temporary stores."""
import argparse
import csv
import io
import json
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from shop.main import create_app
from tara.ops import release_confirmation
from workapps import forms, reports
from workapps.storage import connect


def open_engine(path):
    return create_app(path, env={"WRITE_ENABLED": "true"}, background=False).state.tara


def feed(adapter, org, period, rows):
    # This represents new source data from the application, never a release or ticket change.
    with connect(adapter.path, write=True) as db:
        assert db.execute("UPDATE reports SET data=?,period=? WHERE org=?",
                          (json.dumps(rows, ensure_ascii=False), period, org)).rowcount == 1


def version(adapter, org):
    with connect(adapter.path) as db:
        return dict(db.execute("SELECT writer,operation,period,data FROM reports WHERE org=?", (org,)).fetchone())


def mismatches(payload, rows):
    # Independent of the adapter's own 'ready' check. Missing and surplus fields fail too.
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    expected = ["Kampanye", "Kunjungan", "Pendaftaran"]
    assert reader.fieldnames == expected
    parsed = list(reader)
    return abs(len(rows) - len(parsed)) + sum(
        actual != dict(zip(expected, row, strict=True)) for actual, row in zip(parsed, rows)
    )


def verify(payload, rows):
    """Require an exact file match in both the API tests and the initial repair check."""
    assert mismatches(payload, rows) == 0, "The CSV does not match its source"


def batch(rng, period, n=100):
    words = ("Banyuwangi", "東京", "البيانات", "ᮘᮔ᮪ᮓᮥᮀ", "Bogor", "é", "e\u0301", "São Luís", "서울", "🇮🇩")
    signs = (",", ",,", '"', '""', "\r", "\n", "\r\n", "  ", ",\n", '",\r\n', "", " / ")
    return [[f"{rng.choice(signs)}{rng.choice(words)}{rng.choice(signs)}{period}.{i} "
             f"{rng.choice(words)}{rng.choice(signs)}", str(rng.randrange(200, 5000)), str(rng.randrange(100))]
            for i in range(n)]


def trial(root, first, seed):
    engine = open_engine(root)
    adapter = engine.projects["reports"]
    one = engine.provision()[2]
    two = engine.provision(one.org)[2]
    outsider = engine.provision()[2]
    control = version(adapter, outsider.org)
    feed(adapter, one.org, 1, first)
    initial = version(adapter, one.org)
    assert initial["writer"] == reports.OLD and initial["operation"] is None
    assert adapter.page(one)["status"] == "failed", "The displayed availability hid a broken export"
    try:
        adapter.file(one)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("The original implementation did not reproduce the defect")
    tickets = [(person, engine.submit(person, uuid4().hex, "reports", message)["id"])
               for person, message in [(one, "Laporannya gak bisa diunduh"), (two, "Download file gagal")]]
    for _ in tickets:
        assert engine.process_one()
    results = [engine.ticket(person, key) for person, key in tickets]
    assert all(x["verified"] and x["outcome"] == "code_fix" for x in results), [x["status"] for x in results]
    assert len({x["problem_id"] for x in results}) == 1
    changes = sum(s["kind"] == "action" for x in results for s in x["steps"])
    assert changes == 1
    changed = version(adapter, one.org)
    assert changed["writer"] == reports.FIXED and changed["operation"]
    assert (changed["period"], changed["data"]) == (initial["period"], initial["data"])
    verify(adapter.file(one), first)
    assert adapter.page(two)["status"] == "ready"
    engine = open_engine(root)
    adapter = engine.projects["reports"]
    rng = random.Random(seed)
    total = failed_before = failed_after = batches = 0
    for period in range(2, 14):
        rows = batch(rng, period)
        feed(adapter, one.org, period, rows)
        original = version(adapter, one.org)
        assert original["operation"] == changed["operation"] and original["writer"] == reports.FIXED
        output = adapter.file(two)
        failed_after += mismatches(output, rows)
        assert not failed_after, f"Export changed after restart at period {period}"
        assert adapter.page(two)["status"] == "ready"
        assert adapter.file(one) == output and original == version(adapter, one.org)
        for row in rows:
            try:
                failed_before += bool(mismatches(reports.render(reports.OLD, [row]), [row]))
            except csv.Error:
                failed_before += 1
        total += len(rows)
        batches += 1
    assert 0 < failed_before < total
    assert version(adapter, outsider.org) == control
    assert not engine.process_one()
    with connect(engine.path) as db:
        defects = db.execute("SELECT count(*) FROM problems WHERE operation=? AND fixed IS NOT NULL",
                             (changed["operation"],)).fetchone()[0]
        extra = db.execute("SELECT count(*) FROM tickets").fetchone()[0] - len(tickets)
        assert defects == 1 and extra == 0
    return dict(seed=seed, reporters=len(tickets), defects=defects, changes=changes, untouched_input=True,
                isolated=True, restarted=True, later_batches=batches, fresh_rows=total, prior_mismatches=failed_before,
                fixed_mismatches=failed_after, additional_reports=extra)


def contention(root, rounds=30, count=4):
    now = 20000
    engine = create_app(root, env={"WRITE_ENABLED": "true"}, background=False, clock=lambda: now).state.tara
    project = engine.projects["reports"]
    original = project.diagnose
    sync = Barrier(count, timeout=15)

    def diagnosed(*args):
        finding = original(*args)
        sync.wait()
        return finding

    project.diagnose = diagnosed
    with ThreadPoolExecutor(count) as pool:
        for _ in range(rounds):
            now += 61  # Separate bursts without weakening the intake limit.
            first = engine.provision()[2]
            reporters = [first, *(engine.provision(first.org)[2] for _ in range(count-1))]
            ids = [engine.submit(r, uuid4().hex, "reports", "Unduhan file gagal")["id"] for r in reporters]
            assert all(pool.map(lambda _: engine.process_one(), ids))
            tickets = [engine.ticket(r, key) for r, key in zip(reporters, ids, strict=True)]
            assert all(c["verified"] and c["problem_id"] for c in tickets)
            assert len({c["problem_id"] for c in tickets}) == 1
            assert sum(s["kind"] == "action" for c in tickets for s in c["steps"]) == 1
    with connect(engine.path) as db:
        verified, problems, spaces = db.execute("""SELECT count(*), count(DISTINCT problem_id), count(DISTINCT org)
                                                   FROM tickets WHERE verified=1""").fetchone()
    with connect(project.path) as db:
        changes = db.execute("SELECT count(*) FROM reports WHERE operation IS NOT NULL").fetchone()[0]
    assert verified == count*rounds and changes == problems == spaces == rounds
    return dict(workspaces=spaces, simultaneous_reporters=count, verified_tickets=verified,
                shared_defects=problems, changes=changes)


def confirmations(root):
    """Rehearse a human-approved change on temporary data, then add previously unseen users."""
    engine = open_engine(root)
    app = engine.projects["forms"]
    first = engine.provision()[2]
    other_org = engine.provision()[2]
    reporters = [first, engine.provision(first.org)[2]]
    saved = {}
    problems = set()
    for person in reporters:
        code, body = app.send(person, forms.TOPICS[0])
        assert code == 500
        saved[person] = body["reference"]
        ticket = engine.submit(person, uuid4().hex, "forms", "Habis klik kirim malah error", body["reference"])
        assert engine.process_one()
        result = engine.ticket(person, ticket["id"])
        assert result["status"] == "developer" and not result["verified"]
        problems.add(result["problem_id"])
    assert len(problems) == 1 and app.page(first)["release"] == forms.OLD
    problem = problems.pop()
    change = release_confirmation(engine, problem, forms.FIXED, "TEST-17")
    assert change["changed"] == len(reporters)
    engine = open_engine(root)
    app = engine.projects["forms"]
    assert release_confirmation(engine, problem, forms.FIXED, "TEST-17")["changed"] == 0
    assert app.page(other_org)["release"] == forms.OLD
    for person, ref in saved.items():
        page = app.page(person)
        assert page["reference"] == ref and page["confirmation"] == f"Pengajuan {ref} tersimpan."
    with connect(app.path) as db:
        assert {r[0] for r in db.execute("SELECT request_id FROM submissions")} == set(saved.values())
        assert db.execute("SELECT count(*) FROM confirmations").fetchone()[0] == len(saved)
    newcomers = [engine.provision(first.org)[2] for _ in range(10)]
    expected = set(saved.values())
    for person in reporters + newcomers:
        assert app.send(person, "")[0] == 422
        for topic in forms.TOPICS:
            code, body = app.send(person, topic)
            ref = body["reference"]
            assert code == 200 and body["detail"] == f"Pengajuan {ref} tersimpan.", "New confirmation failed"
            if person in saved and topic == forms.TOPICS[0]:
                assert ref == saved[person]
            else:
                assert ref not in expected
            expected.add(ref)
    with connect(app.path) as db:
        rows = db.execute("SELECT request_id FROM submissions WHERE state='SAVED'").fetchall()
        assert len(rows) == len(expected) and {r[0] for r in rows} == expected
    return dict(approval="simulated local operator", release=change["release"], originals=len(saved),
                new_people=len(newcomers), distinct_submissions=len(rows), fresh_submissions=len(rows)-len(saved),
                validation_checks=len(newcomers)+len(saved), restarted=True, isolated=True)


def run():
    inputs = {"comma": ",Sulawesi, Flores", "quoted": '"Maluku"', "newline": "Pelita\r\nUtara"}
    with tempfile.TemporaryDirectory(prefix="tara-regression-") as d:
        runs = {kind: trial(Path(d)/kind, [[name, "301", "71"]], 611+i) for i,(kind,name) in enumerate(inputs.items())}
        concurrent = contention(Path(d)/"race")
        verified_forms = confirmations(Path(d)/"forms")
    return dict(contention=concurrent, forms=verified_forms,
                scope="Local isolated workspaces. Synthetic data. No model or remote calls.",
                previous=reports.OLD, current=reports.FIXED, trials=runs,
                rows=sum(r["fresh_rows"] for r in runs.values()),
                prior_mismatches=sum(r["prior_mismatches"] for r in runs.values()),
                fixed_mismatches=sum(r["fixed_mismatches"] for r in runs.values()))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this check without Python -O.")
    if Path(reports.__file__).resolve().parents[1] != Path.cwd().resolve():
        raise SystemExit("Regression checks must import the application in the tested directory.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Save a separate result without replacing prior evidence.")
    path = parser.parse_args().output
    if path and path.exists():
        raise SystemExit("Choose a new path to preserve the previous evaluation.")
    evidence = json.dumps(run(), ensure_ascii=False, indent=2)
    if path:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("x", encoding="utf-8") as dest:
            dest.write(evidence+"\n")
    print(evidence)
