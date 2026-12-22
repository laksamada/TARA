import hashlib
import math
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator


COOKIE = "sela_session"
MAX_AGE = 30 * 86400
_HASH_SLOTS = BoundedSemaphore(2)


def text_value(value: str, minimum: int, maximum: int, message: str) -> str:
    if any(unicodedata.category(c).startswith("C") and c not in "\t\r\n" for c in value):
        raise HTTPException(422, message)
    value = " ".join(unicodedata.normalize("NFC", value).split())
    if not minimum <= len(value) <= maximum:
        raise HTTPException(422, message)
    return value


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Credentials(Input):
    email: str
    password: str = Field(repr=False)

    @field_validator("email")
    @classmethod
    def valid_email(cls, raw: str) -> str:
        email = raw.strip().lower()
        local, _, domain = email.partition("@")
        parts = domain.split(".")
        if (len(email) > 254 or not email.isascii() or not 1 <= len(local) <= 64
                or local.startswith(".") or local.endswith(".") or ".." in local
                or not re.fullmatch(r"[a-z0-9._+!%&'-]+", local) or len(parts) < 2
                or not all(re.fullmatch(r"[a-z0-9-]{1,63}", p) and not p.startswith("-")
                           and not p.endswith("-") for p in parts)):
            raise HTTPException(422, "Periksa kembali alamat email.")
        return email

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: str) -> str:
        if not 10 <= len(value) <= 128 or not value.strip() or any(
                unicodedata.category(c) in {"Cc", "Cs"} for c in value):
            raise HTTPException(422, "Gunakan kata sandi sepanjang 10 sampai 128 karakter.")
        return value


class Registration(Credentials):
    name: str

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        return text_value(value, 2, 80, "Isi nama dengan 2 sampai 80 karakter.")


def _password_hash(password, salt):
    with _HASH_SLOTS:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3,
                              maxmem=64 * 1024 * 1024, dklen=32)


def _digest(value):
    return hashlib.sha256(value.encode()).digest()


@dataclass(frozen=True)
class Session:
    owner: str
    user: dict | None
    csrf: str = field(repr=False)
    digest: bytes = field(repr=False)
    owners: tuple[str, ...]


def _check_origin(request, secure):
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise HTTPException(403, "Buka kembali halaman toko untuk melanjutkan.")
    origin = request.headers.get("origin")
    if origin:
        try:
            parts = urlsplit(origin)
        except ValueError:
            raise HTTPException(403, "Alamat permintaan tidak valid.") from None
        host = request.headers.get("host", "").lower()
        scheme = "https" if secure else request.url.scheme
        if (parts.scheme != scheme or parts.netloc.lower() != host or not host
                or parts.path or parts.query or parts.fragment):
            raise HTTPException(403, "Alamat permintaan tidak sesuai.")


def _merge(db, guest, owner):
    db.execute(
        """INSERT OR IGNORE INTO favorites(owner,product_id)
           SELECT ?,product_id FROM favorites WHERE owner=?""", (owner, guest))
    db.execute(
        """INSERT INTO cart(owner,product_id,quantity)
           SELECT ?,product_id,quantity FROM cart WHERE owner=?
           ON CONFLICT(owner,product_id) DO UPDATE SET quantity=max(cart.quantity,
               min(10,cart.quantity+excluded.quantity,(SELECT stock FROM products WHERE id=excluded.product_id)))""",
        (owner, guest),
    )
    db.execute("DELETE FROM favorites WHERE owner=?", (guest,))
    db.execute("DELETE FROM cart WHERE owner=?", (guest,))
    # Retain the guest ID for its private support thread, never for order authorization.
    db.execute("UPDATE customers SET merged_into=? WHERE id=? AND email IS NULL", (owner, guest))
    db.execute("DELETE FROM sessions WHERE owner=?", (guest,))


class Auth:
    def __init__(self, connect, clock, secure):
        self.connect = connect
        self.clock = clock
        self.secure = secure

    def limit(self, group: str, subject: str, ceiling: int, seconds=600):
        now = self.clock()
        key = _digest(group + "|" + subject)
        with self.connect(write=True) as db:
            db.execute("DELETE FROM rate_limits WHERE expires<=?", (now,))
            hit = db.execute(
                """INSERT INTO rate_limits VALUES(?,?,1)
                   ON CONFLICT(digest) DO UPDATE SET hits=hits+1 RETURNING hits,expires""",
                (key, now + seconds),
            ).fetchone()
            if hit["hits"] > ceiling:
                wait = max(1, math.ceil(hit["expires"] - now))
                raise HTTPException(429, "Terlalu banyak percobaan. Coba lagi beberapa saat lagi.",
                                    headers={"Retry-After": str(wait)})

    def _read(self, db, digest) -> Session | None:
        row = db.execute(
            """SELECT s.owner,s.csrf,c.name,c.email FROM sessions s JOIN customers c ON c.id=s.owner
               WHERE s.digest=? AND s.expires>? AND c.merged_into IS NULL""",
            (digest, self.clock()),
        ).fetchone()
        if not row:
            return None
        owner = row["owner"]
        user = {"name": row["name"], "email": row["email"]} if row["email"] else None
        guests = db.execute("SELECT id FROM customers WHERE merged_into=?", (owner,))
        return Session(owner, user, row["csrf"], digest, (owner, *(item[0] for item in guests)))

    def require_current(self, db, session):
        current = db.execute(
            "SELECT 1 FROM sessions WHERE digest=? AND owner=? AND expires>?",
            (session.digest, session.owner, self.clock()),
        ).fetchone()
        if not current:
            raise HTTPException(401, "Sesi berakhir. Muat ulang halaman.")

    def _issue(self, db, response: Response, owner=None) -> Session:
        now = self.clock()
        if owner is None:
            owner = secrets.token_hex(16)
            db.execute("INSERT INTO customers(id,created) VALUES(?,?)", (owner, now))
        token = secrets.token_urlsafe(32)
        digest = _digest(token)
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES(?,?,?,?)",
                   (digest, owner, secrets.token_urlsafe(32), now + MAX_AGE))
        response.set_cookie(COOKIE, token, max_age=MAX_AGE, secure=self.secure, httponly=True,
                            samesite="lax", path="/")
        return self._read(db, digest)

    def session(self, request: Request, *, bootstrap: Response | None = None) -> Session:
        raw = request.cookies.get(COOKIE, "")
        current = None
        if re.fullmatch(r"[a-zA-Z0-9_-]{43}", raw):
            with self.connect() as db:
                current = self._read(db, _digest(raw))
        if current is None:
            if request.method != "GET" or bootstrap is None:
                raise HTTPException(401, "Sesi berakhir. Muat ulang halaman.")
            _check_origin(request, self.secure)
            self.limit("sessions", request.client.host if request.client else "unknown", 180)
            with self.connect(write=True) as db:
                return self._issue(db, bootstrap)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            _check_origin(request, self.secure)
            header = request.headers.get("x-csrf-token", "")
            if not header.isascii() or not secrets.compare_digest(current.csrf, header):
                raise HTTPException(403, "Sesi berubah. Muat ulang halaman sebelum mencoba lagi.")
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                raise HTTPException(415, "Format permintaan tidak didukung.")
            self.limit("changes", current.owner, 120, seconds=60)
        return current

    def authenticate(self, request: Request, response: Response, data: Credentials) -> Session:
        guest = self.session(request)
        if guest.user:
            raise HTTPException(409, "Keluar dari akun saat ini sebelum berganti akun.")
        self.limit("auth-ip", request.client.host if request.client else "unknown", 60)
        self.limit("auth-email", data.email, 10)
        registering = isinstance(data, Registration)
        with self.connect() as db:
            known = db.execute("SELECT id,salt,password_hash FROM customers WHERE email=?",
                               (data.email,)).fetchone()
        salt = known["salt"] if known and not registering else secrets.token_bytes(16)
        hashed = _password_hash(data.password, salt)
        if not registering and (not known or not secrets.compare_digest(known["password_hash"], hashed)):
            raise HTTPException(401, "Email atau kata sandi tidak sesuai.")
        with self.connect(write=True) as db:
            self.require_current(db, guest)
            if registering:
                owner = secrets.token_hex(16)
                added = db.execute(
                    """INSERT INTO customers(id,created,name,email,salt,password_hash)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(email) DO NOTHING""",
                    (owner, self.clock(), data.name, data.email, salt, hashed),
                ).rowcount
                if not added:
                    raise HTTPException(409, "Email sudah terdaftar. Silakan masuk.")
            else:
                owner = known["id"]
            _merge(db, guest.owner, owner)
            db.execute("DELETE FROM rate_limits WHERE digest=?", (_digest("auth-email|" + data.email),))
            return self._issue(db, response, owner)

    def logout(self, request: Request, response: Response) -> Session:
        session = self.session(request)
        with self.connect(write=True) as db:
            self.require_current(db, session)
            db.execute("DELETE FROM sessions WHERE digest=?", (session.digest,))
            return self._issue(db, response)
