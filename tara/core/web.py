"""Request guards shared by the staff API and the public intake."""
import base64
import hashlib
import hmac
import ipaddress
import json
import math
import re
import secrets
import time

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from .settings import origin_of


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Refused(HTTPException):
    """An error with a stable code next to the sentence shown to people."""
    def __init__(self, status, detail, code=None, headers=None):
        super().__init__(status, detail, headers)
        self.code = code


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def token():
    return secrets.token_urlsafe(32)


TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def new_id(prefix):
    return prefix + "-" + secrets.token_hex(5).upper()


def same_origin(request, origin):
    """Reject writes that a browser says came from another site."""
    site = request.headers.get("sec-fetch-site")
    if site not in (None, "same-origin", "none"):
        raise Refused(403, "Buka kembali halaman Tara untuk melanjutkan.")
    sent = request.headers.getlist("origin")
    if len(sent) > 1 or (sent and sent[0] != origin):
        raise Refused(403, "Alamat permintaan tidak sesuai.")
    if not sent and site is None:
        raise Refused(403, "Alamat permintaan tidak dikenali.")


def json_only(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise Refused(415, "Gunakan format JSON.")


def client_address(request, settings):
    """Trust a proxy header only when the operator named the one their host overwrites."""
    value = request.client.host if request.client else "unknown"
    if settings.client_ip_header:
        sent = request.headers.get(settings.client_ip_header, "").strip()
        if re.fullmatch(r"[0-9a-fA-F.:]{3,45}", sent):
            value = sent
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return value
    if address.version == 4 or address.ipv4_mapped:
        return value
    # One IPv6 subscriber holds a whole /64, so single addresses would not limit anyone.
    return str(ipaddress.ip_network((address, 64), strict=False))


def limit(db, group, subject, ceiling, seconds, now):
    """Count one attempt inside an open write transaction."""
    key = digest(group + "|" + subject)
    db.execute("DELETE FROM limits WHERE expires<=?", (now,))
    hits, expires = db.execute("""INSERT INTO limits VALUES(?,?,1)
        ON CONFLICT(digest) DO UPDATE SET hits=hits+1 RETURNING hits,expires""", (key, now + seconds)).fetchone()
    if hits > ceiling:
        return max(1, math.ceil(expires - now))
    return 0


def throttle(database, group, subject, ceiling, seconds, now):
    # The count must survive the refusal, so raise only after the transaction commits.
    with database.write() as db:
        wait = limit(db, group, subject, ceiling, seconds, now)
    if wait:
        raise Refused(429, "Terlalu banyak percobaan. Coba lagi sebentar lagi.", "limit", {"Retry-After": str(wait)})


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError("base64")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_frame(key, site_key, origin, now=None, ttl=7200):
    body = _b64(json.dumps({"k": site_key, "o": origin, "e": int((now or time.time()) + ttl),
                            "n": secrets.token_hex(8)}, separators=(",", ":")).encode())
    return body + "." + _b64(hmac.new(key, b"frame." + body.encode(), hashlib.sha256).digest())


def read_frame(key, value, site_key, now=None):
    """Return the page origin the server saw, or raise."""
    try:
        body, mark = value.split(".")
        good = hmac.compare_digest(_unb64(mark), hmac.new(key, b"frame." + body.encode(), hashlib.sha256).digest())
        data = json.loads(_unb64(body)) if good else {}
        valid = good and data["k"] == site_key and data["e"] > (now or time.time())
        origin = data["o"] if valid else None
    except (ValueError, KeyError, TypeError):
        origin = None
    if not origin:
        raise Refused(403, "Formulir sudah kedaluwarsa. Tutup lalu buka lagi.", "frame")
    return origin


def read_identity(secret, value, site_key, now=None):
    """Validate a short-lived HS256 token made by the host's own server."""
    now = now or time.time()
    try:
        if len(value) > 4096:
            raise ValueError
        head, body, mark = value.split(".")
        if json.loads(_unb64(head)).get("alg") != "HS256":
            raise ValueError
        want = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_unb64(mark), want):
            raise ValueError
        data = json.loads(_unb64(body))
        issued, expires, subject, name = data["iat"], data["exp"], data["sub"], data.get("name")
        if (data["aud"] != site_key or type(issued) not in (int, float) or type(expires) not in (int, float)
                or not 0 < expires - issued <= 600 or issued > now + 60 or expires < now - 60
                or not isinstance(subject, str) or not 1 <= len(subject) <= 128
                or not (name is None or isinstance(name, str))):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeError, RecursionError):
        raise Refused(401, "Identitas dari situs tidak dapat diperiksa. Muat ulang halaman.", "identity") from None
    return subject, " ".join((name or "").split())[:80] or None


def valid_origin(value):
    try:
        return origin_of(value)
    except ValueError:
        raise Refused(422, "Tulis alamat situs lengkap, misalnya https://toko.example.") from None
