"""The analysis worker: checks permission around every model call and stores one proposal or one handoff."""
import hashlib
import json
import logging
import threading
from contextlib import contextmanager

from tara.ai.models import ModelError
from tara.core import flow, jobs
from tara.core.db import pack
from tara.core.web import new_id
from tara.repo.base import STOPPED, RepoError

from . import evidence
from .investigate import Halt, Late, investigate

LOG = logging.getLogger("tara")
DEADLINE = 600
SPARE = 10          # Left after the last call, so that its result or its timeout can still be stored.
LEAST = 30          # Fewer seconds than this are not worth a paid call.
BEAT = 45           # A model call may outlast the lease, so it is renewed while waiting.
WAITING = 3
INTERRUPTED = "Pemeriksaan terhenti sebelum selesai."
FAILURES = {
    "off": "Model untuk membaca kode belum dinyalakan di server ini.",
    "stopped": STOPPED,
    "budget": "Batas biaya model hari ini sudah tercapai. Coba lagi besok atau naikkan anggaran situs ini.",
    "unavailable": "Model tidak bisa dihubungi atau tidak menjawab. Coba lagi nanti.",
    "invalid": "Jawaban model tidak bisa dipakai. Coba lagi.",
    "secret": "Bukti laporan berisi teks yang mirip kata sandi atau kunci, jadi tidak ada yang dikirim ke model.",
    "too_long": "Bukti dan kode yang terkait terlalu panjang untuk diperiksa sekaligus.",
}
SERVER_BUDGET = "Batas biaya model harian untuk seluruh server sudah tercapai. Coba lagi besok atau hubungi pengelola server."
NO_LOCAL = "Model lokal tidak menjawab. Pengelola server perlu menjalankannya dulu, lihat README.md."
OVERTIME = "Pencarian melewati batas 10 menit, jadi dihentikan."


def _failure(error, access):
    if error.code == "budget" and error.detail == "server":
        return SERVER_BUDGET
    # A server that is slow or refuses a request is running. Only a failed connection means that it is not.
    if access == "local" and error.code == "unavailable" and error.detail.startswith("Connect"):
        return NO_LOCAL
    return FAILURES[error.code]


def _why_not(ctx, db, case):
    """What changed since the job started that forbids reading on, or None."""
    problem, project, repo = case
    if ctx.settings.stopped:
        return STOPPED
    row = db.execute("SELECT status FROM problems WHERE id=?", (problem["id"],)).fetchone()
    if row is None or row["status"] != "analysing":
        return "Status masalah ini sudah berubah, jadi pencarian dihentikan."
    now = db.execute("SELECT code_access FROM projects WHERE id=?", (project["id"],)).fetchone()
    if now["code_access"] == "off" or now["code_access"] != project["code_access"]:
        return "Izin membaca kode situs ini diubah, jadi pencarian dihentikan."
    same = db.execute("SELECT * FROM repos WHERE project_id=?", (project["id"],)).fetchone()
    if same is None or tuple(same) != tuple(repo):
        return "Repository situs ini diganti atau dilepas, jadi pencarian dihentikan."
    return None


def _load(ctx, job):
    with ctx.db.read() as db:
        problem = db.execute("SELECT * FROM problems WHERE id=? AND org_id=? AND project_id=?",
                             (job["ref"], job["org_id"], job["project_id"])).fetchone()
        project = db.execute("SELECT * FROM projects WHERE id=? AND org_id=?", (job["project_id"], job["org_id"])).fetchone()
        repo = db.execute("SELECT * FROM repos WHERE project_id=?", (job["project_id"],)).fetchone()
        if problem is None or project is None:
            raise Halt("Masalah ini sudah tidak ada.")
        if repo is None:
            raise Halt("Repository situs ini belum terhubung. Pemilik bisa menghubungkannya di pengaturan kode.")
        case = problem, project, repo
        reason = _why_not(ctx, db, case)
        if reason:
            raise Halt(reason)
        return case, evidence.load(db, problem, str(json.loads(job["input"]).get("instruction") or ""))


@contextmanager
def _alive(job):
    """Keep the lease while a model call blocks this thread."""
    done = threading.Event()

    def beat():
        while not done.wait(BEAT):
            try:
                job.stage()
            except jobs.Cancelled:
                return
            except Exception as error:
                LOG.warning("Lease was not renewed (%s)", type(error).__name__)
    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def handle(ctx, job):
    begin = ctx.clock()
    try:
        case, seen = _load(ctx, job)
        route = ctx.models.code(case[1]["code_access"])

        def step(text=None):
            job.stage(text)     # Raises Cancelled when this worker no longer owns the job.
            with ctx.db.read() as db:
                reason = _why_not(ctx, db, case)
            if reason:
                raise Halt(reason)
            if ctx.clock() - begin > DEADLINE:
                raise Late(OVERTIME)

        def ask(task, system, data, schema):
            left = DEADLINE - (ctx.clock() - begin)
            if left < LEAST:
                raise Late(OVERTIME)
            step()
            try:
                with _alive(job):
                    return ctx.models.run(route, project_id=job["project_id"], task=task, system=system, data=data,
                                          schema=schema, seconds=left - SPARE)
            finally:
                step()
        result = investigate(ctx.open_source(ctx, job["project_id"]), seen, ask, step)
        with ctx.db.write() as db:
            job.finish(db)
            reason = _why_not(ctx, db, case)
            if reason:
                raise Halt(reason)
            (_propose if result.patch else _hand_off)(db, ctx.clock(), job, result)
    except (Halt, RepoError, ModelError) as error:
        message = _failure(error, case[1]["code_access"]) if isinstance(error, ModelError) else str(error)
        LOG.info("Analysis stopped (%s)", getattr(error, "code", type(error).__name__))
        with ctx.db.write() as db:
            job.finish(db, "failed", message)
            failed(db, job, message)


def _open(db, now, job, status, text):
    db.execute("UPDATE problems SET status=?,updated=? WHERE id=? AND status='analysing'", (status, now, job["ref"]))
    flow.event(db, now, job["org_id"], "analysis", text, problem=job["ref"])


def _propose(db, now, job, result):
    if db.execute("SELECT count(*) FROM proposals WHERE project_id=? AND state='ready'", (job["project_id"],)).fetchone()[0] >= WAITING:
        raise Halt(f"Sudah ada {WAITING} usulan yang menunggu di situs ini. Putuskan salah satu dulu.")
    key, patch, reply = new_id("PR"), result.patch, result.reply
    values = {
        "id": key, "org_id": job["org_id"], "project_id": job["project_id"], "problem_id": job["ref"], "job_id": job["id"],
        "summary": result.summary, "reason": result.reason, "confidence": result.confidence,
        "base_commit": result.commit, "branch": result.branch, "diff": patch.diff,
        "diff_hash": hashlib.sha256((result.commit + "\n" + patch.diff).encode()).hexdigest(),
        "blobs": pack(result.blobs), "files": pack(patch.files), "citations": pack(result.citations), "tests": pack(result.tests),
        "files_read": pack(result.files_read), "model": reply.model, "processor": reply.processor, "scripted": int(reply.scripted),
        "created": now}
    db.execute(f"INSERT INTO proposals({','.join(values)}) VALUES({','.join('?' * len(values))})", tuple(values.values()))
    db.execute("UPDATE problems SET handoff=NULL WHERE id=?", (job["ref"],))
    _open(db, now, job, "proposed", f"Usulan {key} siap diperiksa. Belum diuji." + _left_out(result))
    flow.audit(db, now, job["org_id"], "proposal.create", key, f"Usulan untuk {job['ref']} dibuat dengan {reply.processor}.")


def _hand_off(db, now, job, result):
    note = {"summary": result.summary, "checked": result.checked, "files_read": result.files_read, "citations": result.citations,
            "at": flow.iso(now)}
    db.execute("UPDATE problems SET handoff=? WHERE id=?", (pack(note), job["ref"]))
    _open(db, now, job, "open", "Pencarian selesai tanpa usulan perubahan. Hasilnya dicatat untuk pengembang." + _left_out(result))
    flow.audit(db, now, job["org_id"], "analysis.handoff", job["ref"], "Pencarian penyebab selesai tanpa usulan.")


def _left_out(result):
    return "".join(f" {path} tidak dibaca karena {why}." for path, why in result.skipped)


def failed(db, job, message):
    """Called inside the transaction that also ends the job. The problem goes back to the people who can act on it."""
    now = job.clock()
    _open(db, now, job, "open", "Pencarian penyebab berhenti. " + message)
    flow.audit(db, now, job["org_id"], "analysis.failed", job["ref"], message)
