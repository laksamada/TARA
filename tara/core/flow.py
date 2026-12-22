"""Every change of ticket or problem state happens here, inside the caller's write transaction."""
from datetime import datetime, timezone

from .web import new_id

WAIT = 14 * 86400
LABELS = {
    "received": "Diterima", "question": "Perlu satu jawaban", "explained": "Dijawab", "it": "Diperiksa petugas",
    "code": "Perlu perbaikan", "fixing": "Sedang diperbaiki", "released": "Sudah dirilis",
    "verified": "Selesai", "unconfirmed": "Dirilis, belum dikonfirmasi", "closed": "Ditutup",
}
ANSWERS = {
    "received": "Laporanmu sudah tersimpan. Tara sedang memeriksanya.",
    "question": "Laporanmu sudah tersimpan. Satu jawaban singkat bisa mempercepat pemeriksaan.",
    "it": "Laporanmu menunggu diperiksa oleh {contact}.",
    "code": "Ini perlu diperbaiki tim pengembang. Penanggung jawabnya {contact}.",
    "fixing": "Tim pengembang sedang mengerjakan perbaikannya.",
    "released": "Perbaikan sudah dirilis. Coba lagi, lalu beri tahu kami hasilnya.",
    "verified": "Perbaikan sudah dipastikan berhasil. Terima kasih sudah melapor.",
    "unconfirmed": "Perbaikan sudah dirilis, tetapi belum ada konfirmasi. Laporkan lagi kalau masih bermasalah.",
    "explained": "", "closed": "Laporan ini ditutup oleh petugas.",
}
SHIPPED = "Perbaikan dirilis. Menunggu konfirmasi pelapor."
WORKING = ("open", "analysing", "proposed", "fixing")
# True while a reporter's message on a released report waits for staff. Expects the ticket as `t`.
# The outcome of a fix, such as the reporter's own yes, a check or the 14-day notice, answers no message. Neither does 'joined':
# Tara itself linked the report to a problem that was released in the meantime.
REPLIED = """(t.status IN ('released','unconfirmed','verified') AND coalesce((SELECT e.kind='reply' AND e.author='you'
    FROM events e WHERE e.ticket_id=t.id AND e.public=1 AND e.kind NOT IN ('confirmed','verified','unconfirmed','reopened','joined')
    ORDER BY e.id DESC LIMIT 1),0))"""
# True while a report that staff answered waits for its reporter. Sending it to staff again ends that. Expects `t`.
ANSWERED = """(t.status='it' AND coalesce((SELECT e.kind='reply' AND e.author='team' FROM events e WHERE e.ticket_id=t.id
    AND e.kind IN ('reply','routed','returned','still_broken') ORDER BY e.id DESC LIMIT 1),0))"""
# Every change moves the ticket's time by at least what the API shows, also when the clock stands still or goes back.
LATER = "updated=max(?,updated+0.001)"


class Conflict(Exception):
    """The record is no longer in a state that allows this change."""


def iso(value):
    if value is None:
        return None
    return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def event(db, now, org, kind, body, *, ticket=None, problem=None, actor="Tara", author="tara", public=False):
    db.execute("""INSERT INTO events(org_id,ticket_id,problem_id,kind,actor,author,body,public,created)
                  VALUES(?,?,?,?,?,?,?,?,?)""", (org, ticket, problem, kind, actor, author, body, int(public), now))


def audit(db, now, org, action, target, detail="", *, actor_id=None, actor="Tara"):
    db.execute("INSERT INTO audit(org_id,actor_id,actor,action,target,detail,created) VALUES(?,?,?,?,?,?,?)",
               (org, actor_id, actor, action, target, detail[:500], now))


def set_ticket(db, now, ticket_id, status, *, kind=None, answer=None, note=None):
    """kind selects the template in ANSWERS, or 'note' and 'staff' for text written by a person."""
    db.execute(f"""UPDATE tickets SET status=?,answer_kind=?,answer=?,note_id=?,{LATER},
                  released=CASE WHEN ?='released' THEN ? ELSE released END WHERE id=?""",
               (status, kind or status, answer, note, now, status, now, ticket_id))


def enqueue(db, now, kind, ref, org, project, *, by=None, data="{}"):
    """Add a job unless one is already waiting or running for the same record."""
    key = new_id("JB")
    added = db.execute("""INSERT INTO jobs(id,org_id,project_id,kind,ref,input,requested_by,created)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (key, org, project, kind, ref, data, by, now)).rowcount
    return key if added else None


def known(db, project, signature):
    """The problem that reports with this signature belong to. A merge moves them along with their tickets."""
    if not signature:
        return None
    row = db.execute("SELECT * FROM problems WHERE project_id=? AND signature=?", (project, signature)).fetchone()
    if row and db.execute("SELECT 1 FROM tickets WHERE problem_id=? LIMIT 1", (row["id"],)).fetchone():
        return row
    return db.execute("""SELECT b.* FROM tickets t JOIN signals s ON s.ticket_id=t.id JOIN problems b ON b.id=t.problem_id
        WHERE t.project_id=? AND s.signature=? ORDER BY t.created DESC,t.rowid DESC LIMIT 1""",
                      (project, signature)).fetchone() or row


def to_problem(db, now, ticket, *, title, signature=None, problem_id=None, actor=None):
    """Link a ticket to a problem. A matching signature is the only automatic reason to share one. No actor means Tara."""
    by_staff, actor = actor is not None, actor or "Tara"
    org, project = ticket["org_id"], ticket["project_id"]
    row = None
    if problem_id:
        row = db.execute("SELECT * FROM problems WHERE id=? AND org_id=? AND project_id=?",
                         (problem_id, org, project)).fetchone()
        if not row:
            raise LookupError()
    else:
        row = known(db, project, signature)
    old, late = ticket["problem_id"], False
    if row is None:
        key = new_id("PB")
        db.execute("""INSERT INTO problems(id,org_id,project_id,signature,title,created,updated)
                      VALUES(?,?,?,?,?,?,?)""", (key, org, project, signature, title[:90], now, now))
        event(db, now, org, "problem", "Masalah dicatat dari " + ticket["id"] + ".", problem=key, actor=actor)
        status = "open"
    else:
        key, status = row["id"], row["status"]
        # A report from before the release says nothing about the released version.
        late = status in ("released", "verified") and old != key and ticket["created"] <= (row["released"] or 0)
        if status in ("released", "verified", "closed") and not late:
            reopen(db, now, row, "Gejala yang sama dilaporkan lagi di " + ticket["id"] + ".")
            status = "open"
    db.execute("UPDATE tickets SET problem_id=? WHERE id=?", (key, ticket["id"]))
    set_ticket(db, now, ticket["id"], "released" if late else "fixing" if status == "fixing" else "code")
    if old != key:
        event(db, now, org, "linked", "Dihubungkan ke " + key + ".", ticket=ticket["id"], actor=actor)
    if late:
        event(db, now, org, "released" if by_staff else "joined", SHIPPED, ticket=ticket["id"], actor=actor, public=True)
    db.execute("UPDATE problems SET updated=? WHERE id=?", (now, key))
    return key


def reopen(db, now, problem, why, actor="Tara"):
    """Back to the open list. Only a problem that was released counts as a regression."""
    if problem["status"] not in ("fixing", "released", "verified", "closed"):
        raise Conflict()
    shipped = problem["status"] in ("released", "verified")
    db.execute("""UPDATE problems SET status='open',regressions=regressions+?,released=NULL,release_version=NULL,
                  released_by=NULL,updated=? WHERE id=?""", (int(shipped), now, problem["id"]))
    db.execute("""UPDATE proposals SET state='stale',decision_reason=? WHERE problem_id=? AND state IN ('ready','approved')""",
               ("Masalah muncul lagi setelah rilis. " + why if shipped else why, problem["id"]))
    # Reporters who were told about this fix, or about this closing, hear that it no longer holds. A yes from the
    # reporter stands, and so does a ticket that staff closed by itself.
    shut = closing(db, problem)
    rows = db.execute("""SELECT id,status FROM tickets t WHERE problem_id=? AND (status IN ('fixing','released','unconfirmed')
        OR status='verified' AND 'verified'=(SELECT e.kind FROM events e WHERE e.ticket_id=t.id
            AND e.kind IN ('confirmed','verified') ORDER BY e.id DESC LIMIT 1)
        OR status='closed' AND ?=(SELECT e.created FROM events e WHERE e.ticket_id=t.id AND e.kind='closed'
            ORDER BY e.id DESC LIMIT 1))""", (problem["id"], shut and shut["created"])).fetchall()
    for row in rows:
        set_ticket(db, now, row["id"], "code")
        if row["status"] != "fixing":
            event(db, now, problem["org_id"], "reopened", "Laporan ini dibuka lagi." if row["status"] == "closed"
                  else "Perbaikan yang dirilis belum menyelesaikan masalah.", ticket=row["id"], public=True)
        # Only the report that caused this is news for the alert channel. Its own event follows this one.
        event(db, now, problem["org_id"], "alerted", "", ticket=row["id"])
    event(db, now, problem["org_id"], "reopened", why, problem=problem["id"], actor=actor)


def close(db, now, problem, actor, reason):
    """Staff decide that nothing will be changed. The reporters who still wait read the same reason."""
    if problem["status"] != "open":
        raise Conflict()
    db.execute("UPDATE problems SET status='closed',updated=? WHERE id=?", (now, problem["id"]))
    for row in db.execute("SELECT id FROM tickets WHERE problem_id=? AND status IN ('code','it')", (problem["id"],)).fetchall():
        set_ticket(db, now, row["id"], "closed", kind="staff", answer=reason)
        event(db, now, problem["org_id"], "closed", reason, ticket=row["id"], actor=actor, public=True)
    event(db, now, problem["org_id"], "closed", reason, problem=problem["id"], actor=actor)


def closing(db, problem):
    """The event that closed this problem, or None. Its text is the reason."""
    if problem["status"] != "closed":
        return None
    return db.execute("SELECT actor,body,created FROM events WHERE problem_id=? AND kind='closed' ORDER BY id DESC LIMIT 1",
                      (problem["id"],)).fetchone()


def fixing(db, now, problem, actor, text):
    db.execute("UPDATE problems SET status='fixing',updated=? WHERE id=?", (now, problem["id"]))
    for row in db.execute("SELECT id FROM tickets WHERE problem_id=? AND status='code'", (problem["id"],)).fetchall():
        set_ticket(db, now, row["id"], "fixing")
    event(db, now, problem["org_id"], "fixing", text, problem=problem["id"], actor=actor)


def release(db, now, problem, actor, version=None):
    if problem["status"] not in ("open", "proposed", "fixing"):
        raise Conflict()
    db.execute("""UPDATE problems SET status='released',released=?,release_version=?,released_by=?,updated=?
                  WHERE id=?""", (now, version, actor, now, problem["id"]))
    db.execute("""UPDATE proposals SET state='stale',decision_reason='Perbaikan lain sudah dirilis'
                  WHERE problem_id=? AND state='ready'""", (problem["id"],))
    for row in db.execute("SELECT id FROM tickets WHERE problem_id=? AND status IN ('code','fixing','it')",
                          (problem["id"],)).fetchall():
        set_ticket(db, now, row["id"], "released")
        event(db, now, problem["org_id"], "released", SHIPPED, ticket=row["id"], actor=actor, public=True)
    event(db, now, problem["org_id"], "released", "Dirilis" + (f" dalam versi {version}." if version else "."),
          problem=problem["id"], actor=actor)


def confirm(db, now, ticket, works, detail=None):
    """The reporter answers 'Sudah bisa?'. Only a yes can verify."""
    if ticket["status"] not in ("released", "unconfirmed", "verified") or (ticket["status"] == "verified" and works):
        raise Conflict()
    org = ticket["org_id"]
    problem = db.execute("SELECT * FROM problems WHERE id=?", (ticket["problem_id"],)).fetchone()
    who = ticket["reporter_name"] or "Pelapor"
    if works:
        set_ticket(db, now, ticket["id"], "verified")
        event(db, now, org, "confirmed", "Pelapor memastikan sudah bisa.", ticket=ticket["id"], actor=who,
              author="you", public=True)
        if problem and problem["status"] == "released":
            db.execute("UPDATE problems SET status='verified',updated=? WHERE id=?", (now, problem["id"]))
            event(db, now, org, "verified", "Dipastikan oleh pelapor " + ticket["id"] + ".", problem=problem["id"], actor=who)
        return
    if problem and problem["status"] in ("released", "verified"):
        reopen(db, now, problem, "Pelapor " + ticket["id"] + " menyatakan masih bermasalah.")
    # Nobody works on a closed problem, so a person has to look at this report first.
    status = "it" if not problem or problem["status"] == "closed" else "fixing" if problem["status"] == "fixing" else "code"
    set_ticket(db, now, ticket["id"], status)
    event(db, now, org, "still_broken", detail or "Masih bermasalah.", ticket=ticket["id"], actor=who,
          author="you", public=True)


def wrote(db, now, ticket, text):
    """A reporter's message. After an answer or a release it asks for a person again."""
    back = ticket["status"] in ("explained", "closed")
    replied, answered = db.execute(f"SELECT {REPLIED},{ANSWERED} FROM tickets t WHERE t.id=?", (ticket["id"],)).fetchone()
    late = answered or ticket["status"] in ("released", "unconfirmed", "verified") and not replied
    event(db, now, ticket["org_id"], "reply", text, ticket=ticket["id"], actor=ticket["reporter_name"] or "Pelapor",
          author="you", public=True)
    # Not through set_ticket: the earlier answer stays readable for both sides.
    db.execute(f"UPDATE tickets SET status=?,{LATER} WHERE id=?", ("it" if back else ticket["status"], now, ticket["id"]))
    if back or late:
        event(db, now, ticket["org_id"], "returned", "Pelapor menulis lagi, jadi laporan ini perlu ditangani.",
              ticket=ticket["id"])


def verify(db, now, problem, actor, note):
    """Staff record a successful check on the released version."""
    if problem["status"] != "released":
        raise Conflict()
    db.execute("UPDATE problems SET status='verified',updated=? WHERE id=?", (now, problem["id"]))
    for row in db.execute("SELECT id FROM tickets WHERE problem_id=? AND status IN ('released','unconfirmed')",
                          (problem["id"],)).fetchall():
        set_ticket(db, now, row["id"], "verified")
        event(db, now, problem["org_id"], "verified", "Petugas sudah menguji versi yang dirilis.",
              ticket=row["id"], actor=actor, public=True)
    event(db, now, problem["org_id"], "verified", note, problem=problem["id"], actor=actor)


def expire(db, now):
    """After two silent weeks, say so instead of implying success."""
    rows = db.execute("SELECT id,org_id FROM tickets WHERE status='released' AND released<=?", (now - WAIT,)).fetchall()
    for row in rows:
        set_ticket(db, now, row["id"], "unconfirmed")
        event(db, now, row["org_id"], "unconfirmed", "Tidak ada konfirmasi selama 14 hari.", ticket=row["id"], public=True)
    return len(rows)
