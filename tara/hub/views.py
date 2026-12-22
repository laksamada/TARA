"""Database rows to JSON. What an `it` member may not see is removed here, not in the browser."""
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit

from tara.core.flow import ANSWERED, REPLIED, WORKING, closing, iso
from tara.core.settings import Settings, loopback

ROLES = {"owner": "pemilik", "developer": "pengembang", "it": "petugas IT"}
# The list a ticket belongs to: todo, waiting or done. Expects the ticket as `t`.
# Nothing is awaited for an installation test, because triage never reads it. A confirmed report stands for its problem
# when that is open again and no other report does.
STAGE = f"""CASE WHEN t.status IN ('it','code','fixing') AND NOT {ANSWERED} OR {REPLIED}
    OR t.status='verified' AND EXISTS (SELECT 1 FROM problems b WHERE b.id=t.problem_id AND b.status IN {WORKING})
        AND NOT EXISTS (SELECT 1 FROM tickets o WHERE o.problem_id=t.problem_id AND o.status IN ('it','code','fixing')) THEN 'todo'
    WHEN t.status IN ('received','question','it','released') AND t.test=0 THEN 'waiting' ELSE 'done' END"""
# Unread means changed since this person last opened it. Expects the ticket as `t` and one user id.
UNREAD = "NOT EXISTS (SELECT 1 FROM reads r WHERE r.ticket_id=t.id AND r.user_id=? AND r.seen>=t.updated)"


def when(value):
    """Times inside stored JSON may be numbers or text already meant for people."""
    return iso(value) if isinstance(value, (int, float)) else value


def local_ready(settings):
    """A public server that still has the default loopback address has no local model behind it."""
    return loopback(settings.hub_origin) or settings.local_model_url != Settings.local_model_url


def session(ctx, db, who):
    settings = ctx.settings
    orgs = db.execute("""SELECT o.id,o.name,m.role FROM memberships m JOIN orgs o ON o.id=m.org_id
                         WHERE m.user_id=? ORDER BY m.created,o.id""", (who.user_id,)).fetchall()
    github = settings.github_ready and ctx.github is not None
    return {
        "user": {"id": who.user_id, "name": who.name, "email": who.email},
        "org": {"id": who.org_id, "name": who.org}, "orgs": [dict(row) for row in orgs], "role": who.role,
        "csrf": who.csrf, "reauth_until": iso(who.reauth) if who.recent else None, "kit": settings.kit,
        "intake_origin": settings.intake_origin, "local_repos": settings.local_repos is not None,
        "models": {"triage": settings.triage_route, "cloud": settings.cloud_route, "local": local_ready(settings),
                   "stopped": settings.stopped},
        "github": {"configured": github,
                   "install_url": f"https://github.com/apps/{settings.github_slug}" if github else None}}


def members(db, who):
    rows = db.execute("""SELECT u.id,u.name,u.email,m.role,m.projects FROM memberships m JOIN users u ON u.id=m.user_id
                         WHERE m.org_id=? ORDER BY m.created,u.id""", (who.org_id,)).fetchall()
    # A person limited to some projects must not learn the ids of the others from a colleague's row.
    return [{"id": r["id"], "name": r["name"], "email": r["email"], "role": r["role"],
             "projects": None if r["projects"] is None else [p for p in json.loads(r["projects"]) if who.sees(p)],
             "you": r["id"] == who.user_id} for r in rows]


def team(ctx, db, who):
    invites = []
    if who.role == "owner":
        invites = [{"id": r["id"], "role": r["role"], "projects": json.loads(r["projects"]) if r["projects"] else None,
                    "by": r["by"], "created_at": iso(r["created"]), "expires_at": iso(r["expires"])}
                   for r in db.execute("""SELECT i.*,u.name AS by FROM invites i LEFT JOIN users u ON u.id=i.created_by
                       WHERE i.org_id=? AND i.used IS NULL AND i.expires>? ORDER BY i.created DESC""",
                                       (who.org_id, ctx.clock()))]
    return {"members": members(db, who), "invites": invites}


# Projects

def origins(db, project_id):
    return [r["origin"] for r in db.execute("SELECT origin FROM origins WHERE project_id=? ORDER BY position,origin",
                                            (project_id,))]


def summary(db, who, row):
    counts = db.execute(f"""SELECT count(*) AS total, max(t.created) AS last,
        coalesce(sum(t.test=0 AND {STAGE}<>'done'),0) AS open,
        coalesce(sum(t.test=0 AND {UNREAD}),0) AS unread
        FROM tickets t WHERE t.project_id=?""", (who.user_id, row["id"])).fetchone()
    seen = db.execute("SELECT * FROM installs WHERE project_id=?", (row["id"],)).fetchone()
    proposals = db.execute("SELECT count(*) FROM proposals WHERE project_id=? AND state='ready'",
                           (row["id"],)).fetchone()[0] if who.coder else 0
    connected = seen and seen["script_at"] and seen["origin_at"]
    return {"id": row["id"], "name": row["name"], "sample": bool(row["sample"]),
            "status": "disabled" if not row["key_active"] else "connected" if connected else "waiting",
            "unread": counts["unread"], "open": counts["open"], "proposals": proposals,
            "last_report_at": iso(counts["last"]), "origins": origins(db, row["id"])}


def project(ctx, db, who, row):
    settings = ctx.settings
    contact = db.execute("SELECT id,name FROM users WHERE id=?", (row["contact_id"],)).fetchone()
    repo = db.execute("SELECT * FROM repos WHERE project_id=?", (row["id"],)).fetchone() if who.coder else None
    day = datetime.fromtimestamp(ctx.clock(), timezone.utc).strftime("%Y-%m-%d")
    spent = db.execute("SELECT coalesce(sum(coalesce(billed,reserved)),0) FROM calls WHERE project_id=? AND day=?",
                       (row["id"], day)).fetchone()[0]
    return summary(db, who, row) | {
        "site_key": row["site_key"],
        "snippet": f'<script src="{settings.intake_origin}/widget/v1.js" data-site="{row["site_key"]}" crossorigin async></script>',
        "report_url": f"{settings.intake_origin}/r/{row['site_key']}", "contact": dict(contact),
        "ticket_cap": row["ticket_cap"], "budget_usd": row["budget"], "spent_today_usd": round(spent, 6),
        "code_access": row["code_access"], "capture_errors": bool(row["capture_errors"]),
        "identity_enabled": row["identity_secret"] is not None,
        "alert_host": urlsplit(row["alert_url"]).hostname if row["alert_url"] and who.role == "owner" else None,
        "repo": {"kind": repo["kind"], "name": repo["name"], "branch": repo["branch"],
                 "connected_at": iso(repo["created"])} if repo else None,
        "created_at": iso(row["created"])}


def install(row):
    step = lambda name: {"ok": bool(row and row[name]), "at": iso(row[name]) if row else None}
    refused = row and row["refused_origin"]
    return {"script": step("script_at"), "origin": step("origin_at"), "report": step("report_at"),
            "identity": step("identity_at"),
            "refused": {"origin": row["refused_origin"], "at": iso(row["refused_at"])} if refused else None,
            "checked_at": iso(row["checked_at"]) if row else None}


def note(row):
    return {"id": row["id"], "title": row["title"], "body": row["body"], "updated_at": iso(row["updated"])}


# Tickets

TICKETS = f"""SELECT t.*,p.name AS project,s.page,b.status AS problem_status,{UNREAD} AS unread FROM tickets t
    JOIN projects p ON p.id=t.project_id LEFT JOIN signals s ON s.ticket_id=t.id LEFT JOIN problems b ON b.id=t.problem_id"""


def ticket_row(row):
    return {"id": row["id"], "project": {"id": row["project_id"], "name": row["project"]}, "message": row["message"],
            "status": row["status"], "unread": bool(row["unread"]), "verified_identity": row["reporter_sub"] is not None,
            "page": row["page"], "problem_id": row["problem_id"], "problem_status": row["problem_status"], "test": bool(row["test"]),
            "created_at": iso(row["created"]), "updated_at": iso(row["updated"])}


def signals(row, coder):
    if row is None:
        return None
    data = json.loads(row["data"])
    text = lambda name: data.get(name) or ""
    return {"page": row["page"] or text("page"), "title": data.get("title"), "browser": text("browser"),
            "viewport": text("viewport"), "locale": text("locale"), "release": data.get("release"),
            "errors": [{"message": e.get("message", ""), "stack": e.get("stack") if coder else None,
                        "at": when(e.get("at"))} for e in data.get("errors") or []],
            "requests": [{"method": r.get("method", ""), "path": r.get("path", ""), "status": r.get("status", 0),
                          "at": when(r.get("at"))} for r in data.get("requests") or []]}


def timeline(db, column, key):
    """`column` is a literal: ticket_id or problem_id. Alert markers are bookkeeping, not history."""
    rows = db.execute(f"SELECT * FROM events WHERE {column}=? AND kind<>'alerted' ORDER BY id", (key,))
    return [{"at": iso(r["created"]), "kind": r["kind"], "actor": r["actor"],
             # Reporters see their own rows as "you". For staff that person is the reporter.
             "author": "reporter" if r["author"] == "you" else r["author"], "text": r["body"],
             "public": bool(r["public"])} for r in rows]


def ticket(db, who, key):
    row = db.execute(TICKETS + " WHERE t.id=? AND t.org_id=?", (who.user_id, key, who.org_id)).fetchone()
    observed = db.execute("SELECT * FROM signals WHERE ticket_id=?", (key,)).fetchone()
    linked = db.execute("SELECT * FROM problems WHERE id=?", (row["problem_id"],)).fetchone()
    similar = db.execute("SELECT id,title FROM problems WHERE id=? AND project_id=?",
                         (row["similar_id"], row["project_id"])).fetchone() if who.coder else None
    return ticket_row(row) | {
        "masked": json.loads(row["masked"]),
        "reporter": {"name": row["reporter_name"], "contact": row["contact"], "verified": row["reporter_sub"] is not None},
        "signals": signals(observed, who.coder), "reason": row["reason"],
        "question": {"key": row["question"], "answer": row["question_answer"]} if row["question"] else None,
        "similar": dict(similar) if similar else None, "timeline": timeline(db, "ticket_id", key),
        "problem": problem_card(db, linked, who.coder) if linked else None, "outcome_note": row["answer"]}


# Problems and proposals

def current_proposal(db, problem):
    """The newest proposal, while it still says something about the present state."""
    row = db.execute("SELECT * FROM proposals WHERE problem_id=? ORDER BY created DESC,rowid DESC LIMIT 1",
                     (problem["id"],)).fetchone()
    if row and (row["state"] == "ready"
                or row["state"] == "approved" and problem["status"] in ("fixing", "released", "verified")):
        return row
    return None


def problem_card(db, row, coder=True):
    reports = db.execute("SELECT count(*) FROM tickets WHERE problem_id=?", (row["id"],)).fetchone()[0]
    proposal = current_proposal(db, row) if coder else None
    return {"id": row["id"], "title": row["title"] if coder else None, "status": row["status"], "reports": reports,
            "proposal_id": proposal["id"] if proposal else None}


def job(row, now):
    started, ended = row["started"], row["finished"] or now
    return {"id": row["id"], "kind": row["kind"], "state": row["state"], "stage": row["stage"],
            "started_at": iso(started), "elapsed": round(max(0, ended - started), 1) if started else 0,
            "error": row["error"]}


def proposal(row):
    parsed = {name: json.loads(row[name]) for name in ("files", "citations", "tests", "files_read")}
    plain = {name: row[name] for name in ("id", "problem_id", "state", "summary", "reason", "confidence", "base_commit",
                                          "branch", "diff", "diff_hash", "model", "processor")}
    decided = {"by": row["decided_by"], "at": iso(row["decided"]), "reason": row["decision_reason"]} if row["decided"] else None
    return plain | parsed | {"scripted": bool(row["scripted"]), "created_at": iso(row["created"]), "decided": decided}


def waiting(row):
    return {"id": row["id"], "problem_id": row["problem_id"], "title": row["title"], "summary": row["summary"],
            "project": {"id": row["project_id"], "name": row["project"]}, "created_at": iso(row["created"])}


def handoff(text):
    if not text:
        return None
    data = json.loads(text)
    return {"summary": data.get("summary", ""), "checked": data.get("checked") or [],
            "files_read": data.get("files_read") or [], "citations": data.get("citations") or [], "at": when(data.get("at"))}


def problem(ctx, db, who, row, blocked):
    current = current_proposal(db, row)
    latest = db.execute("SELECT * FROM jobs WHERE kind='analysis' AND ref=? ORDER BY created DESC,rowid DESC LIMIT 1",
                        (row["id"],)).fetchone()
    history = db.execute("""SELECT id,state,summary,created FROM proposals WHERE problem_id=? AND id<>?
                            ORDER BY created DESC,rowid DESC LIMIT 50""", (row["id"], current["id"] if current else ""))
    tickets = db.execute(TICKETS + " WHERE t.problem_id=? AND t.org_id=? ORDER BY t.created DESC,t.id DESC LIMIT 200",
                         (who.user_id, row["id"], who.org_id))
    name = db.execute("SELECT name FROM projects WHERE id=?", (row["project_id"],)).fetchone()["name"]
    closed = closing(db, row)
    return problem_card(db, row) | {
        "project": {"id": row["project_id"], "name": name}, "signature": row["signature"],
        "regressions": row["regressions"], "tickets": [ticket_row(t) for t in tickets], "traceback": row["traceback"],
        "job": job(latest, ctx.clock()) if latest else None, "proposal": proposal(current) if current else None,
        "history": [{"id": h["id"], "state": h["state"], "summary": h["summary"], "created_at": iso(h["created"])}
                    for h in history],
        "handoff": handoff(row["handoff"]), "can_analyse": {"ok": blocked is None, "reason": blocked},
        "released": {"at": iso(row["released"]), "version": row["release_version"], "by": row["released_by"]}
        if row["released"] else None,
        "closed": {"at": iso(closed["created"]), "by": closed["actor"], "reason": closed["body"]} if closed else None,
        "timeline": timeline(db, "problem_id", row["id"])}


def activity(row):
    return {"at": iso(row["created"]), "actor": row["actor"], "action": row["action"], "target": row["target"],
            "detail": row["detail"]}
