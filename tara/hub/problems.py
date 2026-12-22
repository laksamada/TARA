"""What a developer does with a problem: evidence, analysis, release and verification."""
import re
from typing import Literal

from pydantic import Field

from tara.core import flow, jobs
from tara.core.db import pack
from tara.core.text import CONTROL, clean_path, mask, secrets_in, tidy
from tara.core.web import Input, Refused

from . import views
from .access import missing
from .forms import Text
from .proposals import unreadable
from .tickets import own_change

WAITING = 3
# Script addresses in browser stacks point at source files. Keep the path, drop the host and query.
ADDRESS = re.compile(r"(?i)\bhttps?://[^\s/()<>\"']{1,253}(/[^\s?#()<>\"':]{0,1000})?(?:[?#][^\s:()<>\"']{0,1000})?")


class Traceback(Input):
    text: str


class Analyse(Input):
    instruction: Text("Petunjuk", 0, 500, lines=True) = ""


class Release(Input):
    version: Text("Versi", 0, 60) | None = None


class Reopen(Input):
    seen: Literal["fixing", "released", "verified", "closed"] = Field(alias="from")
    reason: Text("Alasan", 3, 500, lines=True)


class Close(Input):
    reason: Text("Alasan", 3, 300, lines=True)


class Verify(Input):
    note: Text("Catatan", 10, 500, lines=True)


def safe(text, label):
    """Refuse a secret by line number, then mask personal details. The value is never repeated."""
    plain = CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    found = secrets_in(plain)
    if found:
        raise Refused(422, f"{label} berisi sesuatu yang tampak seperti kata sandi atau kunci di baris {found[0]}. "
                           "Hapus bagian itu, lalu kirim lagi.", "secret")
    text = ADDRESS.sub(lambda m: clean_path(m[1] or "/"), tidy(plain))
    return mask(text)[0]


def blocked(ctx, db, problem):
    """Why an analysis cannot start now, or None. Shown in the interface and enforced on the route."""
    if problem["status"] == "analysing" or db.execute("""SELECT 1 FROM jobs WHERE kind='analysis' AND ref=?
            AND state IN ('queued','running')""", (problem["id"],)).fetchone():
        return "Pencarian penyebab sedang berjalan."
    if problem["status"] != "open":
        return {"proposed": "Putuskan dulu usulan yang sudah ada.",
                "fixing": "Masalah ini sedang diperbaiki."}.get(problem["status"], "Masalah ini sudah selesai ditangani.")
    project = db.execute("SELECT * FROM projects WHERE id=?", (problem["project_id"],)).fetchone()
    reason = unreadable(ctx, db, project)
    if reason:
        return reason
    if project["code_access"] == "cloud" and ctx.settings.cloud_route == "off":
        return "Server ini belum punya model cloud untuk membaca kode."
    if project["code_access"] == "local" and not views.local_ready(ctx.settings):
        return "Server ini belum punya model lokal untuk membaca kode."
    busy = db.execute("""SELECT (SELECT count(*) FROM proposals WHERE project_id=? AND state='ready')
        + (SELECT count(*) FROM jobs WHERE project_id=? AND kind='analysis' AND state IN ('queued','running'))""",
                      (project["id"], project["id"])).fetchone()[0]
    if busy >= WAITING:
        return f"Sudah ada {WAITING} usulan yang menunggu di situs ini. Putuskan salah satu dulu."
    return None


def routes(api, ctx, gate):
    def detail(db, who, problem_id):
        row = who.find(db, "problems", problem_id)
        return views.problem(ctx, db, who, row, blocked(ctx, db, row))

    def record(db, who, action, target, text):
        flow.audit(db, ctx.clock(), who.org_id, action, target, text, actor_id=who.user_id, actor=who.name)

    @api.get("/problems/{problem_id}")
    def show(problem_id: str, who: gate.coder):
        with who.read() as db:
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/traceback")
    def traceback(problem_id: str, body: Traceback, who: gate.coder):
        if len(body.text) > 20000:
            raise Refused(422, "Traceback maksimal 20.000 karakter.")
        text, now = safe(body.text, "Traceback"), ctx.clock()
        if not text:
            raise Refused(422, "Tempel traceback dulu.")
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            db.execute("UPDATE problems SET traceback=?,updated=? WHERE id=?", (text, now, problem_id))
            flow.event(db, now, row["org_id"], "traceback", "Traceback ditambahkan.", problem=problem_id, actor=who.name)
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/analyse")
    def analyse(problem_id: str, body: Analyse, who: gate.coder):
        instruction, now = safe(body.instruction, "Petunjuk"), ctx.clock()
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            reason = blocked(ctx, db, row)
            if reason:
                raise Refused(409, reason, "blocked")
            key = flow.enqueue(db, now, "analysis", problem_id, row["org_id"], row["project_id"], by=who.user_id,
                               data=pack({"instruction": instruction}))
            db.execute("UPDATE problems SET status='analysing',updated=? WHERE id=?", (now, problem_id))
            flow.event(db, now, row["org_id"], "analysing", "Pencarian penyebab di kode dimulai.", problem=problem_id,
                       actor=who.name)
            record(db, who, "analysis.start", problem_id, "Pencarian penyebab di kode dimulai.")
            return views.job(who.find(db, "jobs", key), now)

    @api.post("/problems/{problem_id}/take")
    def take(problem_id: str, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            if row["status"] != "open":
                raise Refused(409, "Masalah ini tidak sedang menunggu dikerjakan.", "state")
            with own_change(db, who, problem_id):
                flow.fixing(db, ctx.clock(), row, who.name, "Dikerjakan langsung tanpa usulan Tara.")
            record(db, who, "problem.take", problem_id, "Dikerjakan langsung tanpa usulan Tara.")
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/release")
    def release(problem_id: str, body: Release, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            try:
                with own_change(db, who, problem_id):
                    flow.release(db, ctx.clock(), row, who.name, body.version or None)
            except flow.Conflict:
                why = {"analysing": "Batalkan dulu pencarian penyebabnya.", "closed": "Masalah ini sudah ditutup. Buka lagi dulu."}
                raise Refused(409, why.get(row["status"], "Masalah ini sudah ditandai dirilis."), "state") from None
            record(db, who, "problem.release", problem_id, "Ditandai sudah dirilis"
                   + (f" dalam versi {body.version}." if body.version else "."))
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/reopen")
    def reopen(problem_id: str, body: Reopen, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            # A reporter's yes in between does not change what "Masih bermasalah" means.
            shipped = {"released", "verified"}
            if body.seen != row["status"] and not {body.seen, row["status"]} <= shipped:
                raise Refused(409, "Status masalah ini baru saja berubah. Lihat status terbarunya.", "state")
            what = {"fixing": "Dikembalikan ke daftar", "closed": "Dibuka lagi"}.get(row["status"], "Masih bermasalah")
            try:
                with own_change(db, who, problem_id):
                    flow.reopen(db, ctx.clock(), row, f"{what}: {body.reason}", who.name)
            except flow.Conflict:
                raise Refused(409, "Masalah ini masih ada di daftar yang perlu dikerjakan.", "state") from None
            record(db, who, "problem.reopen", problem_id, what + ".")
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/close")
    def close(problem_id: str, body: Close, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            try:
                with own_change(db, who, problem_id):
                    flow.close(db, ctx.clock(), row, who.name, body.reason)
            except flow.Conflict:
                raise Refused(409, "Hanya masalah yang belum dikerjakan yang bisa ditutup.", "state") from None
            record(db, who, "problem.close", problem_id, "Ditutup tanpa perubahan kode.")
            return detail(db, who, problem_id)

    @api.post("/problems/{problem_id}/verify")
    def verify(problem_id: str, body: Verify, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "problems", problem_id)
            try:
                with own_change(db, who, problem_id):
                    flow.verify(db, ctx.clock(), row, who.name, body.note)
            except flow.Conflict:
                raise Refused(409, "Tandai sudah dirilis dulu, lalu catat hasil uji versi itu.", "state") from None
            record(db, who, "problem.verify", problem_id, "Hasil uji setelah rilis dicatat.")
            return detail(db, who, problem_id)

    @api.post("/jobs/{job_id}/cancel")
    def cancel(job_id: str, who: gate.coder):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "jobs", job_id)
            # Cancelling triage would leave a report waiting for nobody.
            if row["kind"] != "analysis":
                raise missing()
            done = jobs.cancel(db, now, job_id, who.name)
            if done is None:
                raise Refused(409, "Pencarian ini sudah selesai.", "state")
            record(db, who, "analysis.cancel", row["ref"], "Pencarian penyebab dibatalkan.")
            return views.job(done, now)
