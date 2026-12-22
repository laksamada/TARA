"""Sign-up, sign-in, passwords, invitations and password resets."""
import hashlib
import hmac
import secrets
import threading

from fastapi import Request, Response

from tara.core import flow
from tara.core.web import TOKEN, Input, Refused, client_address, digest, new_id, throttle, token

from . import samples, views
from .access import COOKIE, cookie_digest, load, missing
from .forms import Email, Password, Text

SESSION = 14 * 86400
REAUTH = 15 * 60
# scrypt needs 32 MB per run. Two at a time keeps a login flood from exhausting memory.
HASHING = threading.BoundedSemaphore(2)
# Waiting requests hold a worker thread that report forms and /health also need, so only a few may wait.
QUEUE = threading.BoundedSemaphore(8)
WRONG = "Email atau kata sandi tidak cocok."
MEMBER = "SELECT 1 FROM users u JOIN memberships m ON m.user_id=u.id WHERE u.email=?"


class SignUp(Input):
    email: Email
    password: Password
    name: Text("Nama", 1, 80)
    org: Text("Nama organisasi", 2, 80)


class Login(Input):
    email: str
    password: str


class Reauth(Input):
    password: str


class NewPassword(Input):
    current: str
    password: Password


class Switch(Input):
    org_id: str


class Accept(Input):
    email: Email = None
    password: Password = None
    name: Text("Nama", 1, 80) = None


class Reset(Input):
    password: Password


def scramble(password, salt):
    if not QUEUE.acquire(blocking=False):
        raise Refused(503, "Tara sedang ramai. Coba lagi sebentar lagi.", "busy", {"Retry-After": "5"})
    try:
        with HASHING:
            return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024, dklen=32)
    finally:
        QUEUE.release()


def matches(row, password):
    """Always hash, so an unknown email takes as long as a known one."""
    password = password if len(password) <= 128 else ""
    made = scramble(password, row["salt"] if row else b"tara-unknown-user")
    return hmac.compare_digest(made, row["password"] if row else bytes(32)) and row is not None


def add_user(db, now, email, name, password):
    """`password` is a (salt, hash) pair made before the transaction started."""
    key = new_id("US")
    db.execute("INSERT INTO users VALUES(?,?,?,?,?,?)", (key, email, name, *password, now))
    return key


def fresh(password):
    salt = secrets.token_bytes(16)
    return salt, scramble(password, salt)


def may_sign_up(ctx, db):
    return ctx.settings.open_signup or not db.execute("SELECT 1 FROM users LIMIT 1").fetchone()


def routes(api, ctx, gate):
    def begin(db, now, user_id, org_id, request):
        """Replace whatever session this browser had. Only the digest is stored."""
        value = token()
        db.execute("DELETE FROM sessions WHERE expires<=? OR digest=?", (now, cookie_digest(request)))
        db.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?)",
                   (digest(value), user_id, org_id, token(), now, now + SESSION, now + REAUTH))
        return value, views.session(ctx, db, load(ctx, db, digest(value)))

    def move(db, who, org_id):
        """Another open tab still shows the old organisation. The new token makes its writes fail until it reloads."""
        db.execute("UPDATE sessions SET org_id=?,csrf=? WHERE digest=?", (org_id, token(), who.digest))
        return views.session(ctx, db, load(ctx, db, who.digest))

    def carry(response, value):
        response.set_cookie(COOKIE, value, max_age=SESSION, path="/api", httponly=True, samesite="lax",
                            secure=ctx.settings.secure)

    def limited(group, subject, ceiling, seconds):
        throttle(ctx.db, group, subject, ceiling, seconds, ctx.clock())

    def check_password(request, email, password):
        """Return the user row, or refuse after counting the attempt.

        The account limit includes the address. Otherwise anyone who knows an email could lock that person out.
        """
        address = client_address(request, ctx.settings)
        limited("login-address", address, 50, 900)
        limited("login-email", digest(email) + "|" + address, 10, 900)
        with ctx.db.read() as db:
            row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not matches(row, password):
            raise Refused(401, WRONG, "login")
        return row

    def check_own(who, password):
        limited("reauth", who.user_id, 10, 900)
        with ctx.db.read() as db:
            row = db.execute("SELECT * FROM users WHERE id=?", (who.user_id,)).fetchone()
        if not matches(row, password):
            raise Refused(403, "Kata sandi tidak cocok.", "password")

    def unchanged(db, row):
        """The password was checked outside the write transaction. It may have been replaced since."""
        now = db.execute("SELECT password FROM users WHERE id=?", (row["id"],)).fetchone()
        if now is None or now["password"] != row["password"]:
            raise Refused(401, WRONG, "login")

    @api.get("/session")
    def session(request: Request):
        who = gate.optional(request)
        with ctx.db.read() as db:
            if who is None:
                return {"user": None, "signup": may_sign_up(ctx, db), "kit": ctx.settings.kit}
            return views.session(ctx, db, who)

    @api.post("/signup")
    def signup(body: SignUp, request: Request, response: Response):
        limited("signup", client_address(request, ctx.settings), 10, 3600)
        closed = Refused(403, "Pendaftaran ditutup. Minta tautan undangan dari pemilik organisasimu.", "closed")
        with ctx.db.read() as db:
            if not may_sign_up(ctx, db):
                raise closed
        password = fresh(body.password)
        now = ctx.clock()
        with ctx.db.write() as db:
            # Checked again under the write lock: two first sign-ups may arrive together.
            if not may_sign_up(ctx, db):
                raise closed
            if db.execute("SELECT 1 FROM users WHERE email=?", (body.email,)).fetchone():
                raise Refused(409, "Email ini sudah terdaftar. Coba masuk.", "exists")
            user, org = add_user(db, now, body.email, body.name, password), new_id("OR")
            db.execute("INSERT INTO orgs VALUES(?,?,?)", (org, body.org, now))
            db.execute("INSERT INTO memberships VALUES(?,?,'owner',NULL,?)", (org, user, now))
            samples.create(db, now, org, user, ctx.settings.intake_origin)
            flow.audit(db, now, org, "org.create", org, "Organisasi dibuat.", actor_id=user, actor=body.name)
            value, result = begin(db, now, user, org, request)
        carry(response, value)
        return result

    @api.post("/login")
    def login(body: Login, request: Request, response: Response):
        row = check_password(request, body.email.strip().lower()[:254], body.password)
        now = ctx.clock()
        with ctx.db.write() as db:
            unchanged(db, row)
            org = db.execute("SELECT org_id FROM memberships WHERE user_id=? ORDER BY created,org_id LIMIT 1",
                             (row["id"],)).fetchone()
            if org is None:
                raise Refused(403, "Akunmu belum tergabung di organisasi mana pun. Minta undangan baru.", "no_org")
            value, result = begin(db, now, row["id"], org["org_id"], request)
        carry(response, value)
        return result

    @api.post("/logout")
    def logout(who: gate.member, response: Response):
        with ctx.db.write() as db:
            db.execute("DELETE FROM sessions WHERE digest=?", (who.digest,))
        response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="lax", secure=ctx.settings.secure)
        return {}

    @api.post("/reauth")
    def reauth(body: Reauth, who: gate.member):
        check_own(who, body.password)
        until = ctx.clock() + REAUTH
        with who.write() as db:
            db.execute("UPDATE sessions SET reauth=? WHERE digest=?", (until, who.digest))
        return {"until": flow.iso(until)}

    @api.post("/password")
    def password(body: NewPassword, who: gate.member):
        check_own(who, body.current)
        made = fresh(body.password)
        now = ctx.clock()
        with who.write() as db:
            db.execute("UPDATE users SET salt=?,password=? WHERE id=?", (*made, who.user_id))
            db.execute("DELETE FROM sessions WHERE user_id=? AND digest<>?", (who.user_id, who.digest))
            db.execute("DELETE FROM resets WHERE user_id=?", (who.user_id,))
            db.execute("UPDATE sessions SET reauth=? WHERE digest=?", (now + REAUTH, who.digest))
            flow.audit(db, now, who.org_id, "account.password", who.user_id, "Kata sandi diganti. Sesi lain diakhiri.",
                       actor_id=who.user_id, actor=who.name)
        return {}

    @api.post("/org")
    def switch(body: Switch, who: gate.member):
        with who.write() as db:
            if not db.execute("SELECT 1 FROM memberships WHERE org_id=? AND user_id=?",
                              (body.org_id, who.user_id)).fetchone():
                raise missing()
            return move(db, who, body.org_id)

    def lookup(db, table, code):
        """An unused, unexpired link. `table` is a literal below."""
        row = None
        if TOKEN.fullmatch(code):
            row = db.execute(f"SELECT * FROM {table} WHERE digest=? AND used IS NULL AND expires>?",
                             (digest(code), ctx.clock())).fetchone()
        if row is None:
            raise Refused(404, "Tautan ini sudah dipakai atau kedaluwarsa. Minta tautan baru.", "link")
        return row

    @api.get("/invites/{code}")
    def invite(code: str, request: Request):
        limited("link", client_address(request, ctx.settings), 60, 900)
        with ctx.db.read() as db:
            row = lookup(db, "invites", code)
            org = db.execute("SELECT name FROM orgs WHERE id=?", (row["org_id"],)).fetchone()
            return {"org": org["name"], "role": row["role"], "expires_at": flow.iso(row["expires"])}

    @api.post("/invites/{code}/accept")
    def accept(code: str, body: Accept, request: Request, response: Response):
        limited("link", client_address(request, ctx.settings), 60, 900)
        with ctx.db.read() as db:
            lookup(db, "invites", code)
            # An account without any membership opens nothing, so the invitation may set its password again.
            known = body.email and db.execute(MEMBER, (body.email,)).fetchone()
        row = who = made = None
        if body.email is None:
            who = gate.optional(request)
            if who is None:
                raise Refused(401, "Isi email dan kata sandi untuk menerima undangan.", "session")
        elif body.password is None:
            raise Refused(422, "Kata sandi wajib diisi.")
        elif known:
            row = check_password(request, body.email, body.password)
        elif body.name is None:
            raise Refused(422, "Nama wajib diisi.")
        else:
            made = fresh(body.password)
        now = ctx.clock()
        with (who.write() if who else ctx.db.write()) as db:
            link = lookup(db, "invites", code)
            if who:
                user, name = who.user_id, who.name
            elif row:
                unchanged(db, row)
                user, name = row["id"], row["name"]
            elif db.execute(MEMBER, (body.email,)).fetchone():
                raise Refused(409, "Email ini sudah terdaftar. Coba lagi dengan kata sandi akunmu.", "exists")
            else:
                name = body.name
                old = db.execute("UPDATE users SET name=?,salt=?,password=? WHERE email=? RETURNING id",
                                 (name, *made, body.email)).fetchone()
                user = old["id"] if old else add_user(db, now, body.email, name, made)
            if db.execute("SELECT 1 FROM memberships WHERE org_id=? AND user_id=?", (link["org_id"], user)).fetchone():
                raise Refused(409, "Kamu sudah menjadi anggota organisasi ini.", "member")
            db.execute("UPDATE invites SET used=? WHERE id=?", (now, link["id"]))
            db.execute("INSERT INTO memberships VALUES(?,?,?,?,?)",
                       (link["org_id"], user, link["role"], link["projects"], now))
            flow.audit(db, now, link["org_id"], "member.join", user, f"Bergabung sebagai {views.ROLES[link['role']]}.",
                       actor_id=user, actor=name)
            if who:
                return move(db, who, link["org_id"])
            value, result = begin(db, now, user, link["org_id"], request)
        carry(response, value)
        return result

    @api.post("/resets/{code}")
    def reset(code: str, body: Reset, request: Request, response: Response):
        limited("link", client_address(request, ctx.settings), 60, 900)
        with ctx.db.read() as db:
            lookup(db, "resets", code)
        made = fresh(body.password)
        now = ctx.clock()
        with ctx.db.write() as db:
            link = lookup(db, "resets", code)
            orgs = db.execute("SELECT org_id FROM memberships WHERE user_id=?", (link["user_id"],)).fetchall()
            # An owner may only reset accounts that belong to their organisation alone. Membership can change later.
            if len(orgs) != 1:
                raise Refused(409, "Tautan ini tidak berlaku lagi untuk akunmu.", "link")
            user = db.execute("SELECT * FROM users WHERE id=?", (link["user_id"],)).fetchone()
            db.execute("UPDATE users SET salt=?,password=? WHERE id=?", (*made, user["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
            db.execute("DELETE FROM resets WHERE user_id=?", (user["id"],))
            flow.audit(db, now, orgs[0]["org_id"], "account.reset", user["id"],
                       "Kata sandi diatur ulang lewat tautan. Semua sesi lama diakhiri.",
                       actor_id=user["id"], actor=user["name"])
            value, result = begin(db, now, user["id"], orgs[0]["org_id"], request)
        carry(response, value)
        return result
