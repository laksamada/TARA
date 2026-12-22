"""Sites: settings, origins, keys, notes, install check and the alert channel."""
import json
import secrets
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field

from tara.core import flow
from tara.core.db import pack
from tara.core.text import secrets_in
from tara.core.web import Input, Refused, digest, new_id, token, valid_origin

from . import alerts, views
from .access import missing
from .forms import Text
from .proposals import stop_reading

ORIGINS, NOTES = 20, 30
CHECK = 15 * 60
Name = Text("Nama situs", 2, 80)
Origin = Annotated[str, Field(max_length=300)]


class New(Input):
    name: Name
    origin: Origin


class Change(Input):
    name: Name = None
    contact_id: str = None
    ticket_cap: Annotated[int, Field(ge=1, le=5000)] = None
    budget_usd: Annotated[float, Field(ge=0, le=50, allow_inf_nan=False)] = None
    code_access: Literal["off", "local", "cloud"] = None
    capture_errors: bool = None


class Delete(Input):
    confirm: str


class Address(Input):
    origin: Origin


class Key(Input):
    action: Literal["rotate", "disable", "enable"]


class Identity(Input):
    action: Literal["rotate", "disable"]


class Alert(Input):
    url: Annotated[str, Field(max_length=500)] | None


class Note(Input):
    title: Text("Judul", 3, 120)
    body: Text("Isi", 3, 800, lines=True)


class NoteChange(Input):
    title: Text("Judul", 3, 120) = None
    body: Text("Isi", 3, 800, lines=True) = None


def create(db, now, org_id, user_id, name, origin=None, sample=False):
    key = new_id("PJ")
    db.execute("INSERT INTO projects(id,org_id,name,sample,site_key,contact_id,created) VALUES(?,?,?,?,?,?,?)",
               (key, org_id, name, int(sample), site_key(), user_id, now))
    if origin:
        db.execute("INSERT INTO origins VALUES(?,?,0)", (key, origin))
    db.execute("INSERT INTO installs(project_id) VALUES(?)", (key,))
    return key


def site_key():
    return "pk_" + secrets.token_urlsafe(18)


def routes(api, ctx, gate):
    def audit(db, who, action, target, detail):
        flow.audit(db, ctx.clock(), who.org_id, action, target, detail, actor_id=who.user_id, actor=who.name)

    def result(db, who, project_id):
        return views.project(ctx, db, who, who.find(db, "projects", project_id))

    @api.get("/projects")
    def projects(who: gate.member):
        sql, values = who.scope("id")
        with who.read() as db:
            rows = db.execute(f"SELECT * FROM projects WHERE {sql} ORDER BY sample,created,id", values).fetchall()
            return [views.summary(db, who, row) for row in rows]

    @api.post("/projects")
    def add(body: New, who: gate.owner):
        origin, now = valid_origin(body.origin), ctx.clock()
        with who.write() as db:
            key = create(db, now, who.org_id, who.user_id, body.name, origin)
            audit(db, who, "project.create", key, f"Situs {body.name} ditambahkan.")
            return result(db, who, key)

    @api.get("/projects/{project_id}")
    def show(project_id: str, who: gate.member):
        with who.read() as db:
            return result(db, who, project_id)

    @api.patch("/projects/{project_id}")
    def change(project_id: str, body: Change, who: gate.owner):
        given = body.model_dump(exclude_unset=True)
        with who.write() as db:
            row = who.find(db, "projects", project_id)
            access = given.get("code_access", row["code_access"])
            if access not in ("off", row["code_access"]):
                if not who.recent:
                    raise Refused(403, "Masukkan kata sandimu lagi untuk menyalakan akses kode.", "reauth")
                if not db.execute("SELECT 1 FROM repos WHERE project_id=?", (project_id,)).fetchone():
                    raise Refused(409, "Hubungkan repository dulu sebelum menyalakan akses kode.", "repo")
            if "contact_id" in given:
                person = db.execute("SELECT role,projects FROM memberships WHERE org_id=? AND user_id=?",
                                    (who.org_id, given["contact_id"])).fetchone()
                if person is None:
                    raise missing()
                if person["role"] != "owner" and person["projects"] and project_id not in json.loads(person["projects"]):
                    raise Refused(409, "Orang ini belum punya akses ke situs ini.", "contact")
            columns = {"budget_usd": "budget"}
            changed = {columns.get(name, name): value for name, value in given.items()
                       if value != row[columns.get(name, name)]}
            for column, value in changed.items():
                # Column names come from the fields of Change, never from the request.
                db.execute(f"UPDATE projects SET {column}=? WHERE id=?", (value, project_id))
            if access != row["code_access"]:
                stop_reading(db, ctx.clock(), project_id, who.name)
                label = {"off": "dimatikan", "local": "dinyalakan lewat model lokal",
                         "cloud": "dinyalakan lewat model cloud"}[access]
                audit(db, who, "project.code_access", project_id, f"Akses kode {label}.")
            others = sorted(set(changed) - {"code_access"})
            if others:
                words = {"name": "nama", "contact_id": "penanggung jawab", "ticket_cap": "batas laporan",
                         "budget": "anggaran", "capture_errors": "pencatatan error"}
                audit(db, who, "project.change", project_id, "Diubah: " + ", ".join(words[name] for name in others) + ".")
            return result(db, who, project_id)

    @api.delete("/projects/{project_id}")
    def delete(project_id: str, body: Delete, who: gate.owner_now):
        with who.write() as db:
            row = who.find(db, "projects", project_id)
            if body.confirm.strip() != row["name"]:
                raise Refused(422, "Tulis nama situs persis seperti yang tertera.", "confirm")
            db.execute("DELETE FROM projects WHERE id=?", (project_id,))
            # Spending still counts toward the server's daily ceiling, without saying whose it was.
            db.execute("UPDATE calls SET project_id=NULL WHERE project_id=?", (project_id,))
            for table in ("memberships", "invites"):
                for old in db.execute(f"SELECT rowid,projects FROM {table} WHERE org_id=? AND projects IS NOT NULL",
                                      (who.org_id,)).fetchall():
                    kept = [key for key in json.loads(old["projects"]) if key != project_id]
                    db.execute(f"UPDATE {table} SET projects=? WHERE rowid=?", (pack(kept), old["rowid"]))
            audit(db, who, "project.delete", project_id, f"Situs {row['name']} dan semua datanya dihapus.")
        return {}

    @api.post("/projects/{project_id}/origins")
    def add_origin(project_id: str, body: Address, who: gate.owner):
        origin = valid_origin(body.origin)
        with who.write() as db:
            who.find(db, "projects", project_id)
            known = views.origins(db, project_id)
            if origin not in known:
                if len(known) >= ORIGINS:
                    raise Refused(409, f"Satu situs bisa punya paling banyak {ORIGINS} alamat.", "limit")
                db.execute("""INSERT INTO origins SELECT ?,?,coalesce(max(position),-1)+1 FROM origins
                              WHERE project_id=?""", (project_id, origin, project_id))
                audit(db, who, "project.origin_add", project_id, f"Alamat {origin} ditambahkan.")
            return views.origins(db, project_id)

    @api.delete("/projects/{project_id}/origins")
    def remove_origin(project_id: str, body: Address, who: gate.owner):
        origin = valid_origin(body.origin)
        with who.write() as db:
            who.find(db, "projects", project_id)
            known = views.origins(db, project_id)
            if origin not in known:
                raise missing()
            if len(known) == 1:
                raise Refused(409, "Situs harus punya minimal satu alamat. Tambahkan alamat baru dulu.", "last_origin")
            db.execute("DELETE FROM origins WHERE project_id=? AND origin=?", (project_id, origin))
            audit(db, who, "project.origin_remove", project_id, f"Alamat {origin} dihapus.")
            return views.origins(db, project_id)

    @api.post("/projects/{project_id}/key")
    def key(project_id: str, body: Key, who: gate.owner_now):
        with who.write() as db:
            who.find(db, "projects", project_id)
            if body.action == "rotate":
                db.execute("UPDATE projects SET site_key=? WHERE id=?", (site_key(), project_id))
                # The old script no longer works, so earlier install evidence no longer holds.
                db.execute("DELETE FROM installs WHERE project_id=?", (project_id,))
                db.execute("INSERT INTO installs(project_id) VALUES(?)", (project_id,))
            else:
                db.execute("UPDATE projects SET key_active=? WHERE id=?", (int(body.action == "enable"), project_id))
            word = {"rotate": "diganti", "disable": "dimatikan", "enable": "dinyalakan"}[body.action]
            audit(db, who, "project.key", project_id, f"Kunci situs {word}.")
            return result(db, who, project_id)

    @api.post("/projects/{project_id}/identity")
    def identity(project_id: str, body: Identity, who: gate.owner_now):
        secret = token() if body.action == "rotate" else None
        with who.write() as db:
            who.find(db, "projects", project_id)
            db.execute("UPDATE projects SET identity_secret=? WHERE id=?", (secret, project_id))
            db.execute("UPDATE installs SET identity_at=NULL WHERE project_id=?", (project_id,))
            audit(db, who, "project.identity", project_id,
                  "Rahasia identitas dibuat ulang." if secret else "Identitas pengguna dimatikan.")
        return {"secret": secret}

    @api.post("/projects/{project_id}/check")
    def check(project_id: str, who: gate.coder):
        code = secrets.token_urlsafe(16)
        with who.write() as db:
            row = who.find(db, "projects", project_id)
            known = views.origins(db, project_id)
            if row["sample"]:
                page = f"{ctx.settings.intake_origin}/sample/{row['site_key']}"
            elif known:
                page = known[0] + "/"
            else:
                raise Refused(409, "Tambahkan alamat situs dulu.", "origin")
            db.execute("""INSERT INTO installs(project_id,check_digest,check_expires) VALUES(?,?,?)
                          ON CONFLICT(project_id) DO UPDATE SET check_digest=excluded.check_digest,
                          check_expires=excluded.check_expires,checked_at=NULL""",
                       (project_id, digest(code), ctx.clock() + CHECK))
        return {"url": f"{page}?tara_check={code}", "code": code}

    @api.get("/projects/{project_id}/install")
    def install(project_id: str, who: gate.member):
        with who.read() as db:
            who.find(db, "projects", project_id)
            return views.install(db.execute("SELECT * FROM installs WHERE project_id=?", (project_id,)).fetchone())

    # Notes are quoted to reporters word for word and sent to the triage model.
    def clean_note(*parts):
        if any(secrets_in(part) for part in parts if part):
            raise Refused(422, "Catatan ini tampak berisi kata sandi atau kunci. Hapus dulu, karena isinya bisa "
                               "ditampilkan ke pelapor.", "secret")

    def find_note(db, project_id, note_id):
        row = db.execute("SELECT * FROM notes WHERE id=? AND project_id=?", (note_id, project_id)).fetchone()
        if row is None:
            raise missing()
        return row

    @api.get("/projects/{project_id}/notes")
    def notes(project_id: str, who: gate.member):
        with who.read() as db:
            who.find(db, "projects", project_id)
            return [views.note(row) for row in
                    db.execute("SELECT * FROM notes WHERE project_id=? ORDER BY updated DESC,id", (project_id,))]

    @api.post("/projects/{project_id}/notes")
    def add_note(project_id: str, body: Note, who: gate.member):
        clean_note(body.title, body.body)
        key = new_id("NT")
        with who.write() as db:
            who.find(db, "projects", project_id)
            if db.execute("SELECT count(*) FROM notes WHERE project_id=?", (project_id,)).fetchone()[0] >= NOTES:
                raise Refused(409, f"Satu situs bisa punya paling banyak {NOTES} catatan.", "limit")
            db.execute("INSERT INTO notes VALUES(?,?,?,?,?)", (key, project_id, body.title, body.body, ctx.clock()))
            audit(db, who, "note.create", key, "Catatan situs ditambahkan.")
            return views.note(find_note(db, project_id, key))

    @api.patch("/projects/{project_id}/notes/{note_id}")
    def change_note(project_id: str, note_id: str, body: NoteChange, who: gate.member):
        clean_note(body.title, body.body)
        with who.write() as db:
            who.find(db, "projects", project_id)
            row = find_note(db, project_id, note_id)
            db.execute("UPDATE notes SET title=?,body=?,updated=? WHERE id=?",
                       (body.title or row["title"], body.body or row["body"], ctx.clock(), note_id))
            audit(db, who, "note.change", note_id, "Catatan situs diubah.")
            return views.note(find_note(db, project_id, note_id))

    @api.delete("/projects/{project_id}/notes/{note_id}")
    def delete_note(project_id: str, note_id: str, who: gate.member):
        with who.write() as db:
            who.find(db, "projects", project_id)
            find_note(db, project_id, note_id)
            db.execute("DELETE FROM notes WHERE id=?", (note_id,))
            audit(db, who, "note.delete", note_id, "Catatan situs dihapus.")
        return {}

    @api.post("/projects/{project_id}/alert")
    def alert(project_id: str, body: Alert, who: gate.owner):
        url = body.url.strip() if body.url else None
        if url and not alerts.allowed(url):
            raise Refused(422, "Pakai alamat webhook dari Slack atau Discord.", "alert")
        with who.write() as db:
            row = who.find(db, "projects", project_id)
            if url and not row["alert_url"]:
                alerts.skip_existing(db, ctx.clock(), project_id)
            db.execute("UPDATE projects SET alert_url=? WHERE id=?", (url, project_id))
            audit(db, who, "project.alert", project_id,
                  f"Pemberitahuan dikirim ke {urlsplit(url).hostname}." if url else "Pemberitahuan dimatikan.")
            return result(db, who, project_id)

    @api.post("/projects/{project_id}/alert/test")
    def test_alert(project_id: str, who: gate.owner):
        with who.read() as db:
            row = who.find(db, "projects", project_id)
        if not row["alert_url"]:
            raise Refused(409, "Simpan alamat webhook dulu.", "alert")
        return {"ok": alerts.send(ctx, project_id, f"Pesan uji dari Tara untuk {row['name']}.")}
