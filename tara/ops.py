"""Trusted host console. This module has no HTTP route or model tool."""
import argparse
import difflib
import inspect
import json
import re

from shop.main import create_app, service_config
from workapps import forms, reports
from workapps.storage import connect
from .contracts import Denied
from .engine import digest, encode, iso


def queue(engine):
    with connect(engine.path) as db:
        tickets = [dict(row) for row in db.execute("""SELECT id,problem_id,project,team,status
             FROM tickets WHERE status IN ('it','developer') ORDER BY created""")]
    if engine.settings.tickets.is_file():
        with connect(engine.settings.tickets) as db:
            reports = db.execute("""SELECT id,page,reason FROM conversations WHERE status='review'
                                    ORDER BY created""")
            tickets.extend(dict(id=r["id"], project="sela", page=r["page"], team="IT Support",
                                status="it", reason=r["reason"]) for r in reports)
    return tickets


def problem_details(engine, number):
    with connect(engine.path) as db:
        row = db.execute("""SELECT project,problem_id,team,handoff,steps FROM tickets
                           WHERE status='developer' AND problem_id=? LIMIT 1""", (number,)).fetchone()
        if not row:
            raise LookupError()
        return {"project": row["project"], "problem": row["problem_id"], "team": row["team"],
                "reproduce": json.loads(row["handoff"]), "trace": json.loads(row["steps"])}


def show(engine, number):
    """Review a ticket, or compare pinned releases for a developer problem. No changes."""
    if number.startswith("TA-"):
        with connect(engine.path) as db:
            row = db.execute("SELECT * FROM tickets WHERE id=?", (number,)).fetchone()
            if not row:
                raise LookupError()
            return engine.present(row)
    item = problem_details(engine, number)
    if item["project"] == "forms":
        forms.excerpt()
        old, new, candidate = forms.confirmation, forms.confirmed, forms.FIXED
        passed = forms.candidate_passes()
    elif item["project"] == "reports":
        reports.approved_sources()
        old, new, candidate = reports.plain_csv, reports.quoted_csv, reports.FIXED
        passed = reports.regressions(candidate)
    else:
        return item
    diff = difflib.unified_diff(inspect.getsource(old).splitlines(), inspect.getsource(new).splitlines(),
                                fromfile=old.__name__, tofile=new.__name__, lineterm="")
    item["review"] = {"candidate": candidate, "tests_passed": passed, "diff": list(diff)}
    return item


def publish_jira(engine, jira, number, site, project):
    if not jira.configured or (jira.site, jira.project) != (site, project):
        raise Denied()
    item = problem_details(engine, number)
    title = {"forms": "Formulir | Konfirmasi gagal setelah pengajuan tersimpan",
             "reports": "Laporan | Penulisan teks mengubah isi CSV"}[item["project"]]
    steps = [s.replace("workapps/forms.py", "modul formulir").replace("workapps/writers.py", "modul CSV")
             for s in item["reproduce"]]
    incident = digest("tara/" + number)[:32]
    if not jira.enqueue(incident, title, steps):
        raise Denied()
    return jira.status(incident)


def release_confirmation(engine, number, release, change):
    """Promote a separately reviewed release after the operator supplies a change reference."""
    if (release != forms.FIXED or not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,20}-[1-9]\d{0,8}", change)
            or not engine.settings.write_enabled):
        raise Denied()
    app = engine.projects["forms"]
    now = engine.clock()
    with connect(engine.path, write=True) as db:
        problem = db.execute("""SELECT * FROM problems WHERE id=? AND project='forms' AND
                             release=? AND fingerprint=?""", (number, app.profile.release, forms.DEFECT)).fetchone()
        if not problem:
            raise LookupError()
        org = problem["org"]
        tickets = db.execute("SELECT * FROM tickets WHERE org=? AND problem_id=? AND status='developer'",
                             (org, number)).fetchall()
        db.execute("ATTACH DATABASE ? AS app", (str(app.path),))
        active = forms.version(db, org)
        if problem["fixed"] and active == release and problem["operation"] == change:
            return {"verified": True, "release": release, "changed": 0}
        if active != forms.OLD or not tickets or problem["operation"]:
            raise Denied()
        forms.excerpt()
        if not forms.candidate_passes():
            raise Denied()
        before = db.execute("SELECT count(*) FROM app.submissions").fetchone()[0]
        for ticket in tickets:
            row = db.execute("""SELECT request_id,state FROM app.submissions WHERE workspace=?
                              AND request_id=? AND state='SAVED'""",
                             (ticket["space"], ticket["reference"])).fetchone()
            if not row:
                raise Denied()
            try:
                forms.render(active, dict(row))
            except KeyError as exc:
                if exc.args != ("ticket_id",):
                    raise Denied() from None
            else:
                raise Denied()
            if forms.render(release, dict(row)) != f'Pengajuan {row["request_id"]} tersimpan.':
                raise Denied()
        if not engine.settings.write_enabled:
            raise Denied()
        db.execute("UPDATE app.form_releases SET release=?,approval=? WHERE org=? AND release=?",
                   (release, change, org, forms.OLD))
        current = forms.version(db, org)
        if (current != release or db.execute("SELECT count(*) FROM app.submissions").fetchone()[0] != before
                or forms.render(current, {"request_id": "NEW", "state": "SAVED"}) != "Pengajuan NEW tersimpan."):
            raise Denied()
        db.execute("UPDATE problems SET operation=?,fixed=? WHERE id=?", (change, now, number))
        for ticket in tickets:
            steps = json.loads(ticket["steps"])
            steps += [
                dict(kind="human", title="Rilis disetujui pengembang", at=iso(now), detail=f"{change} · {release}"),
                dict(kind="verify", title="Konfirmasi berhasil", at=iso(now),
                     detail="Pengajuan lama dan nomor baru ditampilkan dengan benar. Tidak ada pengiriman ulang."),
            ]
            db.execute("""UPDATE tickets SET status='closed',outcome='code_fix',verified=1,operation=?,
                        updated=?,answer=?,steps=? WHERE id=?""",
                       (change, now, "Pengembang memperbaiki konfirmasi. Buka kembali formulir untuk melihat "
                        "nomor pengajuanmu.", encode(steps), ticket["id"]))
        return {"verified": True, "release": release, "changed": len(tickets)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True, dest="action")
    actions.add_parser("queue")
    actions.add_parser("show").add_argument("number", help="TA ticket or PB developer problem")
    approve = actions.add_parser("release-forms")
    approve.add_argument("problem")
    approve.add_argument("--release", required=True)
    approve.add_argument("--approved-change", required=True)
    jira = actions.add_parser("publish-jira")
    jira.add_argument("problem")
    jira.add_argument("--site", required=True)
    jira.add_argument("--project", required=True)
    args = parser.parse_args()
    data, env = service_config()
    state = create_app(data, env=env, background=False).state
    engine = state.tara
    try:
        if args.action == "queue":
            result = queue(engine)
        elif args.action == "show":
            result = show(engine, args.number)
        elif args.action == "release-forms":
            result = release_confirmation(engine, args.problem, args.release, args.approved_change)
        else:
            result = publish_jira(engine, state.jira, args.problem, args.site, args.project)
    except (LookupError, Denied):
        raise SystemExit("Unknown problem, unapproved operation or failed verification.") from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
