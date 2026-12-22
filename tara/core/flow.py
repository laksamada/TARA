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
WORKING = ("open", "analysing", "proposed", "fixing")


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
    db.execute("""UPDATE tickets SET status=?,answer_kind=?,answer=?,note_id=?,updated=?,
                  released=CASE WHEN ?='released' THEN ? ELSE released END WHERE id=?""",
               (status, kind or status, answer, note, now, status, now, ticket_id))


def enqueue(db, now, kind, ref, org, project, *, by=None, data="{}"):
    """Add a job unless one is already waiting or running for the same record."""
    key = new_id("JB")
    added = db.execute("""INSERT INTO jobs(id,org_id,project_id,kind,ref,input,requested_by,created)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (key, org, project, kind, ref, data, by, now)).rowcount
    return key if added else None


def to_problem(db, now, ticket, *, title, signature=None, problem_id=None, actor="Tara"):
    """Link a ticket to a problem. A matching signature is the only automatic reason to share one."""
    org, project = ticket["org_id"], ticket["project_id"]
    row = None
    if problem_id:
        row = db.execute("SELECT * FROM problems WHERE id=? AND org_id=? AND project_id=?",
                         (problem_id, org, project)).fetchone()
        if not row:
            raise LookupError()
    elif signature:
        row = db.execute("SELECT * FROM problems WHERE project_id=? AND signature=?", (project, signature)).fetchone()
    if row is None:
        key = new_id("PB")
        db.execute("""INSERT INTO problems(id,org_id,project_id,signature,title,created,updated)
                      VALUES(?,?,?,?,?,?,?)""", (key, org, project, signature, title[:90], now, now))
        event(db, now, org, "problem", "Masalah dicatat dari " + ticket["id"] + ".", problem=key, actor=actor)
        status = "open"
    else:
        key, status = row["id"], row["status"]
        if status in ("released", "verified", "closed"):
            reopen(db, now, row, "Gejala yang sama dilaporkan lagi di " + ticket["id"] + ".")
            status = "open"
    old = ticket["problem_id"]
    db.execute("UPDATE tickets SET problem_id=? WHERE id=?", (key, ticket["id"]))
    set_ticket(db, now, ticket["id"], "fixing" if status == "fixing" else "code")
    if old != key:
        event(db, now, org, "linked", "Dihubungkan ke " + key + ".", ticket=ticket["id"], actor=actor)
    db.execute("UPDATE problems SET updated=? WHERE id=?", (now, key))
    return key


def reopen(db, now, problem, why):
    db.execute("""UPDATE problems SET status='open',regressions=regressions+1,released=NULL,release_version=NULL,
                  released_by=NULL,updated=? WHERE id=?""", (now, problem["id"]))
    db.execute("""UPDATE proposals SET state='stale',decision_reason='Masalah muncul lagi setelah rilis'
                  WHERE problem_id=? AND state='ready'""", (problem["id"],))
    # Unanswered reporters were told a fix had shipped. That is no longer known to be true.
    for row in db.execute("SELECT id FROM tickets WHERE problem_id=? AND status='released'", (problem["id"],)).fetchall():
        set_ticket(db, now, row["id"], "code")
        event(db, now, problem["org_id"], "reopened", "Perbaikan yang dirilis belum menyelesaikan masalah.",
              ticket=row["id"], public=True)
    event(db, now, problem["org_id"], "reopened", why, problem=problem["id"])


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
        event(db, now, problem["org_id"], "released", "Perbaikan dirilis. Menunggu konfirmasi pelapor.",
              ticket=row["id"], actor=actor, public=True)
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
    if problem and problem["status"] in ("released", "verified", "closed"):
        reopen(db, now, problem, "Pelapor " + ticket["id"] + " menyatakan masih bermasalah.")
    set_ticket(db, now, ticket["id"], "code" if problem else "it")
    event(db, now, org, "still_broken", detail or "Masih bermasalah.", ticket=ticket["id"], actor=who,
          author="you", public=True)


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
