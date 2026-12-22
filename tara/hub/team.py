"""Members, invitations and roles."""
import json
from typing import Literal

from tara.core import flow
from tara.core.db import pack
from tara.core.web import Input, Refused, digest, new_id, token

from . import views
from .access import missing

INVITE = 72 * 3600
RESET = 24 * 3600
Role = Literal["owner", "developer", "it"]


class Invite(Input):
    role: Role
    projects: list[str] | None = None


class Change(Input):
    role: Role = None
    projects: list[str] | None = None


def routes(api, ctx, gate):
    def chosen(db, who, role, projects):
        """Validated project list as JSON. Owners always see everything."""
        if role == "owner" or projects is None:
            return None
        known = {row["id"] for row in db.execute("SELECT id FROM projects WHERE org_id=?", (who.org_id,))}
        picked = sorted(set(projects))
        if not picked:
            raise Refused(422, "Pilih minimal satu situs.")
        if not known.issuperset(picked):
            raise missing()
        return pack(picked)

    def member(db, who, user_id):
        row = db.execute("""SELECT m.*,u.name FROM memberships m JOIN users u ON u.id=m.user_id
                            WHERE m.org_id=? AND m.user_id=?""", (who.org_id, user_id)).fetchone()
        if row is None:
            raise missing()
        return row

    def keep_owner(db, who, user_id):
        if not db.execute("SELECT 1 FROM memberships WHERE org_id=? AND role='owner' AND user_id<>?",
                          (who.org_id, user_id)).fetchone():
            raise Refused(409, "Organisasi harus punya minimal satu pemilik. Tunjuk pemilik lain dulu.", "last_owner")

    def revoke_links(db, who, user_id):
        """Links handed out by a former owner must not keep working."""
        db.execute("DELETE FROM invites WHERE org_id=? AND created_by=? AND used IS NULL", (who.org_id, user_id))
        db.execute("""DELETE FROM resets WHERE created_by=? AND user_id IN
                      (SELECT user_id FROM memberships WHERE org_id=?)""", (user_id, who.org_id))

    def move_contacts(db, who, user_id):
        """Reporters see the contact's name, so it must be someone who can still open the project."""
        row = db.execute("SELECT * FROM memberships WHERE org_id=? AND user_id=?", (who.org_id, user_id)).fetchone()
        if row and (row["role"] == "owner" or row["projects"] is None):
            return
        kept = json.loads(row["projects"]) if row else []
        owner = db.execute("""SELECT user_id FROM memberships WHERE org_id=? AND role='owner' AND user_id<>?
                              ORDER BY user_id=? DESC,created LIMIT 1""", (who.org_id, user_id, who.user_id)).fetchone()
        db.execute("""UPDATE projects SET contact_id=? WHERE org_id=? AND contact_id=?
                      AND id NOT IN (SELECT value FROM json_each(?))""",
                   (owner["user_id"], who.org_id, user_id, pack(kept)))

    def end_sessions(db, who, user_id):
        db.execute("DELETE FROM sessions WHERE user_id=? AND org_id=? AND digest<>?", (user_id, who.org_id, who.digest))

    def note(db, who, action, target, detail):
        flow.audit(db, ctx.clock(), who.org_id, action, target, detail, actor_id=who.user_id, actor=who.name)

    @api.get("/team")
    def team(who: gate.member):
        with who.read() as db:
            return views.team(ctx, db, who)

    @api.post("/team/invites")
    def invite(body: Invite, who: gate.owner):
        code, key, now = token(), new_id("IV"), ctx.clock()
        with who.write() as db:
            projects = chosen(db, who, body.role, body.projects)
            db.execute("""INSERT INTO invites(id,digest,org_id,role,projects,created_by,created,expires)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (key, digest(code), who.org_id, body.role, projects, who.user_id, now, now + INVITE))
            note(db, who, "invite.create", key, f"Undangan untuk {views.ROLES[body.role]} dibuat.")
        return {"code": code, "url": f"{ctx.settings.hub_origin}/#/undangan/{code}", "expires_at": flow.iso(now + INVITE)}

    @api.delete("/team/invites/{invite_id}")
    def cancel(invite_id: str, who: gate.owner):
        with who.write() as db:
            if not db.execute("DELETE FROM invites WHERE id=? AND org_id=? AND used IS NULL",
                              (invite_id, who.org_id)).rowcount:
                raise missing()
            note(db, who, "invite.cancel", invite_id, "Undangan dibatalkan.")
        return {}

    @api.patch("/team/{user_id}")
    def change(user_id: str, body: Change, who: gate.owner):
        with who.write() as db:
            row = member(db, who, user_id)
            role = body.role or row["role"]
            if row["role"] == "owner" and role != "owner":
                keep_owner(db, who, user_id)
            if "projects" in body.model_fields_set:
                projects = chosen(db, who, role, body.projects)
            else:
                projects = None if role == "owner" else row["projects"]
            if (role, projects) != (row["role"], row["projects"]):
                db.execute("UPDATE memberships SET role=?,projects=? WHERE org_id=? AND user_id=?",
                           (role, projects, who.org_id, user_id))
                end_sessions(db, who, user_id)
                if row["role"] == "owner" and role != "owner":
                    revoke_links(db, who, user_id)
                move_contacts(db, who, user_id)
                reach = "semua situs" if projects is None else f"{len(json.loads(projects))} situs"
                note(db, who, "member.change", user_id, f"Akses {row['name']}: {views.ROLES[role]}, {reach}.")
            return next(m for m in views.members(db, who) if m["id"] == user_id)

    @api.delete("/team/{user_id}")
    def remove(user_id: str, who: gate.owner):
        with who.write() as db:
            row = member(db, who, user_id)
            if row["role"] == "owner":
                keep_owner(db, who, user_id)
            revoke_links(db, who, user_id)
            db.execute("DELETE FROM resets WHERE user_id=?", (user_id,))
            db.execute("DELETE FROM memberships WHERE org_id=? AND user_id=?", (who.org_id, user_id))
            move_contacts(db, who, user_id)
            db.execute("DELETE FROM sessions WHERE user_id=? AND org_id=?", (user_id, who.org_id))
            note(db, who, "member.remove", user_id, f"{row['name']} dikeluarkan dari organisasi.")
        return {}

    @api.post("/team/{user_id}/reset")
    def reset(user_id: str, who: gate.owner):
        code, now = token(), ctx.clock()
        with who.write() as db:
            row = member(db, who, user_id)
            if user_id == who.user_id:
                raise Refused(409, "Untuk akunmu sendiri, pakai menu ganti kata sandi.", "self")
            if db.execute("SELECT 1 FROM memberships WHERE user_id=? AND org_id<>?", (user_id, who.org_id)).fetchone():
                raise Refused(409, "Orang ini juga anggota organisasi lain, jadi kata sandinya tidak bisa diatur ulang "
                                   "dari sini.", "other_org")
            db.execute("DELETE FROM resets WHERE user_id=?", (user_id,))
            db.execute("INSERT INTO resets(digest,user_id,created_by,expires) VALUES(?,?,?,?)",
                       (digest(code), user_id, who.user_id, now + RESET))
            note(db, who, "member.reset", user_id, f"Tautan atur ulang kata sandi untuk {row['name']} dibuat.")
        return {"url": f"{ctx.settings.hub_origin}/#/sandi/{code}", "expires_at": flow.iso(now + RESET)}
