"""The staff queue. Every status change goes through tara.core.flow."""
import re
from contextlib import contextmanager
from typing import Literal

from fastapi import Query

from tara.core import flow, jobs
from tara.core.db import pack
from tara.core.web import Input, Refused

from . import views
from .access import missing
from .forms import Text

PAGE = 50
Message = Text("Pesan", 1, 2000, lines=True)


class Said(Input):
    body: Message


class Route(Input):
    to: Literal["it", "code", "explained"]
    note_id: str | None = None
    body: Message | None = None


class Close(Input):
    reason: Text("Alasan", 3, 300, lines=True)


class Link(Input):
    problem_id: str


@contextmanager
def own_change(db, who, problem_id):
    """Tickets this person has read stay read when their own decision on the problem moves them."""
    read = pack([row["id"] for row in db.execute("""SELECT t.id FROM tickets t JOIN reads r ON r.ticket_id=t.id
        WHERE t.problem_id=? AND r.user_id=? AND r.seen>=t.updated""", (problem_id, who.user_id))])
    yield
    db.execute("""UPDATE reads SET seen=max(seen,(SELECT updated FROM tickets WHERE id=ticket_id))
                  WHERE user_id=? AND ticket_id IN (SELECT value FROM json_each(?))""", (who.user_id, read))


def routes(api, ctx, gate):
    def finish(db, now, who, ticket_id, touched=True):
        """A person's own change must not make the ticket unread for them."""
        if touched:
            db.execute(f"UPDATE tickets SET {flow.LATER} WHERE id=?", (now, ticket_id))
        db.execute("""INSERT INTO reads SELECT ?,id,updated FROM tickets WHERE id=?
                      ON CONFLICT(user_id,ticket_id) DO UPDATE SET seen=max(seen,excluded.seen)""",
                   (who.user_id, ticket_id))
        return views.ticket(db, who, ticket_id)

    def stop_triage(db, now, who, ticket_id):
        """A person has decided, so a late model answer must not overrule them."""
        for row in db.execute("SELECT id FROM jobs WHERE kind='triage' AND ref=? AND state IN ('queued','running')",
                              (ticket_id,)).fetchall():
            jobs.cancel(db, now, row["id"], who.name)

    @api.get("/tickets")
    def tickets(who: gate.member, project: str = "", status: Literal["", "todo", "waiting", "done"] = "",
                q: str = Query("", max_length=100), before: str = ""):
        sql, values = who.scope(table="t")
        with who.read() as db:
            if project:
                who.find(db, "projects", project)
                sql, values = sql + " AND t.project_id=?", [*values, project]
            if status:
                sql, values = sql + f" AND {views.STAGE}=?", [*values, status]
            if q.strip():
                like = "%" + re.sub(r"([\\%_])", r"\\\1", q.strip()) + "%"
                sql += r" AND (t.message LIKE ? ESCAPE '\' OR t.id LIKE ? ESCAPE '\' OR t.reporter_name LIKE ? ESCAPE '\')"
                values += [like] * 3
            if before:
                mark = re.fullmatch(r"(\d{1,12}(?:\.\d{1,20})?)_([A-Za-z0-9-]{1,40})", before)
                if not mark:
                    raise Refused(422, "Halaman berikutnya tidak dikenali. Muat ulang daftar.")
                sql, values = sql + " AND (t.created,t.id)<(?,?)", [*values, float(mark[1]), mark[2]]
            rows = db.execute(f"{views.TICKETS} WHERE {sql} ORDER BY t.created DESC,t.id DESC LIMIT {PAGE + 1}",
                              (who.user_id, *values)).fetchall()
        more = rows[PAGE - 1] if len(rows) > PAGE else None
        return {"items": [views.ticket_row(row) for row in rows[:PAGE]],
                "next": f"{more['created']!r}_{more['id']}" if more else None}

    @api.get("/tickets/{ticket_id}")
    def show(ticket_id: str, who: gate.member):
        with who.write() as db:
            who.find(db, "tickets", ticket_id)
            return finish(db, ctx.clock(), who, ticket_id, touched=False)

    @api.post("/tickets/{ticket_id}/reply")
    def reply(ticket_id: str, body: Said, who: gate.member):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "tickets", ticket_id)
            flow.event(db, now, row["org_id"], "reply", body.body, ticket=ticket_id, actor=who.name, author="team", public=True)
            return finish(db, now, who, ticket_id)

    @api.post("/tickets/{ticket_id}/note")
    def note(ticket_id: str, body: Said, who: gate.member):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "tickets", ticket_id)
            flow.event(db, now, row["org_id"], "note", body.body, ticket=ticket_id, actor=who.name, author="team")
            return finish(db, now, who, ticket_id)

    @api.post("/tickets/{ticket_id}/route")
    def route(ticket_id: str, body: Route, who: gate.member):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "tickets", ticket_id)
            if body.to != "code" and row["status"] in ("fixing", "released", "verified", "unconfirmed"):
                raise Refused(409, "Perbaikan untuk laporan ini sudah berjalan atau sudah dirilis.", "state")
            if body.to != "explained" and body.note_id:
                raise Refused(422, "Catatan situs hanya untuk jawaban langsung.")
            stop_triage(db, now, who, ticket_id)
            say = lambda kind, text: flow.event(db, now, row["org_id"], kind, text, ticket=ticket_id, actor=who.name,
                                                author="team")
            if body.to == "explained":
                if bool(body.note_id) == bool(body.body):
                    raise Refused(422, "Pilih satu catatan situs atau tulis jawabannya.")
                if body.note_id:
                    source = db.execute("SELECT * FROM notes WHERE id=? AND project_id=?",
                                        (body.note_id, row["project_id"])).fetchone()
                    if source is None:
                        raise missing()
                    flow.set_ticket(db, now, ticket_id, "explained", kind="note", answer=source["body"], note=source["id"])
                    say("explained", f"Dijawab dengan catatan \"{source['title']}\".")
                else:
                    flow.set_ticket(db, now, ticket_id, "explained", kind="staff", answer=body.body)
                    # The answer on the ticket is replaced later. The history keeps what the reporter was told.
                    say("explained", "Dijawab langsung oleh petugas: " + body.body)
                return finish(db, now, who, ticket_id)
            if body.to == "it":
                flow.set_ticket(db, now, ticket_id, "it")
                say("routed", "Diteruskan ke petugas.")
            else:
                say("routed", "Ditandai perlu perbaikan kode.")
                seen = db.execute("SELECT signature FROM signals WHERE ticket_id=?", (ticket_id,)).fetchone()
                flow.to_problem(db, now, row, title=row["title"] or " ".join(row["message"].split())[:90],
                                signature=seen["signature"] if seen else None, problem_id=row["problem_id"], actor=who.name)
            if body.body:
                say("note", body.body)
            return finish(db, now, who, ticket_id)

    @api.post("/tickets/{ticket_id}/close")
    def close(ticket_id: str, body: Close, who: gate.member):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "tickets", ticket_id)
            if row["status"] in ("closed", "verified"):
                raise Refused(409, "Laporan ini sudah selesai.", "state")
            stop_triage(db, now, who, ticket_id)
            flow.set_ticket(db, now, ticket_id, "closed", kind="staff", answer=body.reason)
            # The reason is already the answer on the receipt, so it is not repeated as a reply from the team.
            flow.event(db, now, row["org_id"], "closed", body.reason, ticket=ticket_id, actor=who.name, public=True)
            return finish(db, now, who, ticket_id)

    @api.post("/tickets/{ticket_id}/link")
    def link(ticket_id: str, body: Link, who: gate.coder):
        now = ctx.clock()
        with who.write() as db:
            row = who.find(db, "tickets", ticket_id)
            problem = who.find(db, "problems", body.problem_id)
            if problem["project_id"] != row["project_id"]:
                raise missing()
            if row["problem_id"] != problem["id"]:
                if problem["status"] == "closed":
                    raise Refused(409, "Masalah ini sudah ditutup. Buka lagi dulu.", "state")
                if row["status"] == "verified":
                    raise Refused(409, "Laporan ini sudah selesai.", "state")
            stop_triage(db, now, who, ticket_id)
            if row["problem_id"] == problem["id"]:
                # Linking again would reopen a released problem for no reason.
                return finish(db, now, who, ticket_id, touched=False)
            flow.to_problem(db, now, row, title="", problem_id=body.problem_id, actor=who.name)
            return finish(db, now, who, ticket_id)
