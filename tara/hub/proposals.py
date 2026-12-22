"""Approval binds a person to exact bytes. Nothing here writes to a repository."""
import json
import logging

from fastapi import Response

from tara.core import flow, jobs
from tara.core.web import Input, Refused

from . import views
from .forms import Text
from .tickets import own_change

LOG = logging.getLogger("tara")


class Approve(Input):
    diff_hash: str
    base_commit: str


class Reject(Input):
    reason: Text("Alasan", 3, 500)


def unreadable(ctx, db, project):
    """Why Tara may not read this project's code right now, or None."""
    if ctx.settings.stopped:
        return "Pembacaan kode sedang dihentikan oleh pengelola server."
    if not db.execute("SELECT 1 FROM repos WHERE project_id=?", (project["id"],)).fetchone():
        return "Repository situs ini belum terhubung. Pemilik bisa menghubungkannya di pengaturan kode."
    if project["code_access"] == "off":
        return "Akses kode situs ini masih mati. Pemilik bisa menyalakannya di pengaturan kode."
    return None


def settle_stale(db, now, proposal, why):
    """Mark a waiting proposal stale and put its problem back in the open list."""
    db.execute("""UPDATE proposals SET state='stale',decided_by='Tara',decided=?,decision_reason=?
                  WHERE id=? AND state='ready'""", (now, why, proposal["id"]))
    reopen(db, now, proposal, why, "Tara")


def reopen(db, now, proposal, why, actor):
    db.execute("UPDATE problems SET status='open',updated=? WHERE id=? AND status='proposed'", (now, proposal["problem_id"]))
    flow.event(db, now, proposal["org_id"], "proposal", why, problem=proposal["problem_id"], actor=actor)


def stop_reading(db, now, project_id, actor):
    """End analyses that still use the code access or repository being changed."""
    for row in db.execute("""SELECT id FROM jobs WHERE project_id=? AND kind='analysis'
                             AND state IN ('queued','running')""", (project_id,)).fetchall():
        jobs.cancel(db, now, row["id"], actor)


def drop_repo_work(db, now, project_id, actor):
    """A proposal belongs to the repository it was made from."""
    stop_reading(db, now, project_id, actor)
    for row in db.execute("SELECT * FROM proposals WHERE project_id=? AND state='ready'", (project_id,)).fetchall():
        settle_stale(db, now, row, "Repository situs ini diganti atau dilepas.")


def routes(api, ctx, gate):
    stale = lambda: Refused(409, "Kode di repository sudah berubah sejak usulan ini dibuat. Jalankan pencarian lagi.", "stale")

    def approvable(db, who, proposal_id, body):
        row = who.find(db, "proposals", proposal_id)
        problem = who.find(db, "problems", row["problem_id"])
        if row["state"] == "stale":
            raise stale()
        if row["state"] != "ready" or problem["status"] != "proposed":
            raise Refused(409, "Usulan ini sudah diputuskan.", "state")
        if (body.diff_hash, body.base_commit) != (row["diff_hash"], row["base_commit"]):
            raise Refused(409, "Usulan yang kamu lihat berbeda dari yang tersimpan. Muat ulang halaman.", "stale")
        project = who.find(db, "projects", row["project_id"])
        reason = unreadable(ctx, db, project)
        if reason:
            raise Refused(409, reason, "code_access")
        return row, problem

    @api.get("/proposals")
    def waiting(who: gate.coder):
        """Every proposal that needs a decision, oldest first. A project holds at most three."""
        sql, values = who.scope(table="r")
        with who.read() as db:
            return [views.waiting(row) for row in db.execute(
                f"""SELECT r.*,b.title,p.name AS project FROM proposals r JOIN problems b ON b.id=r.problem_id
                    JOIN projects p ON p.id=r.project_id WHERE r.state='ready' AND {sql} ORDER BY r.created,r.id""", values)]

    @api.get("/proposals/{proposal_id}")
    def show(proposal_id: str, who: gate.coder):
        with who.read() as db:
            return views.proposal(who.find(db, "proposals", proposal_id))

    @api.post("/proposals/{proposal_id}/approve")
    def approve(proposal_id: str, body: Approve, who: gate.coder_now):
        with who.read() as db:
            row, _ = approvable(db, who, proposal_id, body)
        want = json.loads(row["blobs"])
        paths = sorted({*want, *(file["path"] for file in json.loads(row["files"]))})
        try:
            # Reading the repository can be slow, so no transaction is open here.
            _, found = ctx.open_source(ctx, row["project_id"]).blobs(paths)
        except Exception as error:
            LOG.warning("Repository could not be checked (%s)", type(error).__name__)
            raise Refused(502, "Repository tidak bisa dibaca sekarang. Usulan belum disetujui. Coba lagi.", "repo") from None
        same = bool(paths) and all(want.get(path) and found.get(path) == want[path] for path in paths)
        now = ctx.clock()
        with who.write() as db:
            row, problem = approvable(db, who, proposal_id, body)
            if same:
                db.execute("UPDATE proposals SET state='approved',decided_by=?,decided=? WHERE id=? AND state='ready'",
                           (who.name, now, proposal_id))
                with own_change(db, who, problem["id"]):
                    flow.fixing(db, now, problem, who.name, f"Usulan {proposal_id} disetujui.")
                flow.audit(db, now, who.org_id, "proposal.approve", proposal_id,
                           f"Usulan untuk {problem['id']} disetujui. Sidik perubahan {row['diff_hash'][:12]}.",
                           actor_id=who.user_id, actor=who.name)
            else:
                settle_stale(db, now, row, "Kode di repository berubah sebelum usulan disetujui.")
                flow.audit(db, now, who.org_id, "proposal.stale", proposal_id,
                           f"Usulan untuk {problem['id']} kedaluwarsa karena kodenya berubah.",
                           actor_id=who.user_id, actor=who.name)
            result = views.proposal(who.find(db, "proposals", proposal_id))
        # Raised after the commit, because the stale mark must survive the refusal.
        if not same:
            raise stale()
        return result

    @api.post("/proposals/{proposal_id}/reject")
    def reject(proposal_id: str, body: Reject, who: gate.coder):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "proposals", proposal_id)
            if row["state"] != "ready":
                raise Refused(409, "Usulan ini sudah diputuskan.", "state")
            db.execute("""UPDATE proposals SET state='rejected',decided_by=?,decided=?,decision_reason=?
                          WHERE id=? AND state='ready'""", (who.name, now, body.reason, proposal_id))
            reopen(db, now, row, f"Usulan {proposal_id} dikembalikan: {body.reason}", who.name)
            flow.audit(db, now, who.org_id, "proposal.reject", proposal_id, f"Usulan untuk {row['problem_id']} ditolak.",
                       actor_id=who.user_id, actor=who.name)
            return views.proposal(who.find(db, "proposals", proposal_id))

    @api.get("/proposals/{proposal_id}/patch")
    def patch(proposal_id: str, who: gate.coder):
        with who.write() as db:
            row = who.find(db, "proposals", proposal_id)
            if row["state"] != "approved":
                raise Refused(409, "Patch baru bisa diunduh setelah usulan disetujui.", "state")
            flow.audit(db, ctx.clock(), who.org_id, "proposal.download", proposal_id, "Patch diunduh.",
                       actor_id=who.user_id, actor=who.name)
        # git apply ignores text before the first file header, so these lines are safe.
        head = [f"Tara proposal {row['id']}", f"Problem {row['problem_id']}", f"Base commit {row['base_commit']}",
                f"Approved by {row['decided_by']} at {flow.iso(row['decided'])}",
                "Not tested by Tara. Run your own tests before release."]
        text = "".join("# " + " ".join(line.split()) + "\n" for line in head) + row["diff"]
        return Response(text.encode(), media_type="text/x-diff",
                        headers={"Content-Disposition": f'attachment; filename="{row["id"]}.patch"',
                                 "X-Content-Type-Options": "nosniff"})
