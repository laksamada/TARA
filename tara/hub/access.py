"""Session, role and project scope. Every staff query goes through Who."""
import hmac
import json
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request

from tara.core.context import Context
from tara.core.db import pack
from tara.core.web import TOKEN, Refused, digest

COOKIE = "tara_hub"
SESSION = """SELECT s.digest,s.user_id,s.org_id,s.csrf,s.reauth,u.name,u.email,o.name AS org,m.role,m.projects
    FROM sessions s JOIN users u ON u.id=s.user_id JOIN orgs o ON o.id=s.org_id
    JOIN memberships m ON m.org_id=s.org_id AND m.user_id=s.user_id WHERE s.digest=? AND s.expires>?"""


def missing():
    """One answer for absent, hidden and foreign records, so ids cannot be probed."""
    return Refused(404, "Data tidak ditemukan.", "missing")


@dataclass(frozen=True)
class Who:
    ctx: Context
    digest: str
    user_id: str
    name: str
    email: str
    org_id: str
    org: str
    role: str
    projects: tuple[str, ...] | None    # None means every project in the organisation
    csrf: str
    reauth: float

    @property
    def coder(self):
        return self.role in ("owner", "developer")

    @property
    def recent(self):
        return self.reauth > self.ctx.clock()

    def sees(self, project_id):
        return self.projects is None or project_id in self.projects

    def scope(self, column="project_id", table=""):
        """SQL condition and values that limit a query to what this person may see."""
        prefix = table + "." if table else ""
        if self.projects is None:
            return f"{prefix}org_id=?", [self.org_id]
        return (f"{prefix}org_id=? AND {prefix}{column} IN (SELECT value FROM json_each(?))",
                [self.org_id, pack(self.projects)])

    def find(self, db, table, key):
        """Read one row by id, or answer 404. `table` is always a literal in this package."""
        sql, values = self.scope("id" if table == "projects" else "project_id")
        row = db.execute(f"SELECT * FROM {table} WHERE id=? AND {sql}", (key, *values)).fetchone()
        if row is None:
            raise missing()
        return row

    def read(self):
        return self.ctx.db.read()

    @contextmanager
    def write(self):
        """A write transaction that first confirms the session and role did not change meanwhile."""
        with self.ctx.db.write() as db:
            current = load(self.ctx, db, self.digest)
            if current is None:
                raise Refused(401, "Sesimu sudah berakhir. Masuk lagi.", "session")
            if (current.org_id, current.role, current.projects) != (self.org_id, self.role, self.projects):
                raise Refused(409, "Aksesmu baru saja berubah. Muat ulang halaman.", "changed")
            yield db


def load(ctx, db, key):
    row = db.execute(SESSION, (key, ctx.clock())).fetchone()
    if row is None:
        return None
    projects = None if row["role"] == "owner" or row["projects"] is None else tuple(json.loads(row["projects"]))
    return Who(ctx, row["digest"], row["user_id"], row["name"], row["email"], row["org_id"], row["org"], row["role"],
               projects, row["csrf"], row["reauth"])


def cookie_digest(request):
    value = request.cookies.get(COOKIE, "")
    return digest(value) if TOKEN.fullmatch(value) else None


@dataclass(frozen=True)
class Gate:
    """Dependencies for route signatures. `_now` variants also need a password check in the last 15 minutes."""
    ctx: Context
    member: Any = None
    coder: Any = None
    owner: Any = None
    coder_now: Any = None
    owner_now: Any = None

    @classmethod
    def build(cls, ctx):
        gate = cls(ctx)
        need = lambda *args, **kw: Annotated[Who, Depends(gate.need(*args, **kw))]
        return cls(ctx, need(), need("owner", "developer"), need("owner"),
                   need("owner", "developer", recent=True), need("owner", recent=True))

    def optional(self, request):
        """The signed-in person or None. Writes must also carry the CSRF token of the session."""
        key = cookie_digest(request)
        if key is None:
            return None
        with self.ctx.db.read() as db:
            who = load(self.ctx, db, key)
        if who and request.method not in ("GET", "HEAD"):
            sent = request.headers.get("x-csrf-token", "")
            if not hmac.compare_digest(sent.encode(), who.csrf.encode()):
                raise Refused(403, "Muat ulang halaman, lalu coba lagi.", "csrf")
        return who

    def need(self, *roles, recent=False):
        def dependency(request: Request):
            who = self.optional(request)
            if who is None:
                raise Refused(401, "Masuk dulu untuk melanjutkan.", "session")
            if roles and who.role not in roles:
                raise Refused(403, "Peranmu tidak punya akses ke bagian ini.", "role")
            if recent and not who.recent:
                raise Refused(403, "Masukkan kata sandimu lagi untuk melanjutkan.", "reauth")
            return who
        return dependency
