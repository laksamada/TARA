import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds")


class Conflict(Exception):
    pass


class Capacity(Exception):
    pass


@dataclass
class Ticket:
    id: str
    space: str
    actor: str
    message: str
    ref: str | None
    site: str | None
    title: str
    related_id: str | None
    created: float
    updated: float = 0
    version: int = 0
    status: str = "RECEIVED"
    summary: str = ""
    question: str | None = None
    answer: str = ""
    team: str | None = None
    owner: str | None = None
    reason: str = ""
    plan: dict = field(default_factory=dict)
    proposal: dict = field(default_factory=dict)
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    operation_key: str = ""
    operation_id: str | None = None
    procedure: str | None = None
    functional_check: str | None = None
    write_attempts: int = 0
    verify_attempts: int = 0
    llm_calls: int = 0
    clarification_count: int = 0
    started: float = 0
    manual: bool = False
    reconciling: bool = False
    resolution_mode: str | None = None
    model: str = "mock"
    profile_revision: str = ""
    error_count: int = 0

    def event(self, now, status, text, by="Tara", code=""):
        self.status, self.summary = status, text
        self.events.append(dict(at=iso(now), status=status, text=text, by=by,
                                version=self.version + 1, code=code))

    def note(self, now, author, text):
        self.notes.append(dict(at=iso(now), author=author, text=text))


@contextmanager
def connect(path, *, write=False):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        if write:
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("PRAGMA query_only=ON")
        yield db
        if db.in_transaction:
            db.commit()
    finally:
        db.close()


def pack(ticket):
    return json.dumps(asdict(ticket), ensure_ascii=False, separators=(",", ":"))


def unpack(row):
    return Ticket(**json.loads(row["body"])) if row else None


class Store:
    def __init__(self, path, *, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.actions = RLock()
        with connect(self.path, write=True) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS workspaces(
                    id TEXT PRIMARY KEY, cookie TEXT UNIQUE, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions(
                    token TEXT PRIMARY KEY, space TEXT NOT NULL, actor TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS tickets(
                    id TEXT PRIMARY KEY, space TEXT NOT NULL, actor TEXT NOT NULL,
                    request_key TEXT NOT NULL, fingerprint TEXT NOT NULL, created REAL NOT NULL,
                    version INTEGER NOT NULL, body TEXT NOT NULL, due REAL,
                    lease TEXT, lease_until REAL, UNIQUE(space,actor,request_key));
                CREATE INDEX IF NOT EXISTS queue ON tickets(due) WHERE due IS NOT NULL;
                CREATE INDEX IF NOT EXISTS history ON tickets(space,created DESC);
                CREATE TABLE IF NOT EXISTS operations(
                    key TEXT PRIMARY KEY, origin TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS resolutions(
                    ticket TEXT PRIMARY KEY, mode TEXT NOT NULL, body TEXT NOT NULL, verified REAL NOT NULL);
                PRAGMA user_version=1;
            """)

    def session(self, cookie, actor):
        now = self.clock()
        with connect(self.path, write=True) as db:
            row = db.execute("SELECT id FROM workspaces WHERE cookie=?", (cookie,)).fetchone()
            if row:
                space = row["id"]
            else:
                cookie = secrets.token_urlsafe(32)
                space = secrets.token_hex(16)
                db.execute("INSERT INTO workspaces VALUES(?,?,?)", (space, cookie, now))
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE space=? AND created<?", (space, now-86400))
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (token, space, actor, now))
        return cookie, token, space

    def identity(self, cookie, token):
        with connect(self.path) as db:
            row = db.execute("""SELECT s.space,s.actor FROM sessions s JOIN workspaces w ON s.space=w.id
                                WHERE s.token=? AND w.cookie=? AND s.created>?""",
                             (token, cookie, self.clock()-86400)).fetchone()
        return (row["space"], row["actor"]) if row else None

    def create(self, ticket, key, fingerprint):
        with connect(self.path, write=True) as db:
            row = db.execute("""SELECT body,fingerprint FROM tickets
                                WHERE space=? AND actor=? AND request_key=?""",
                             (ticket.space, ticket.actor, key)).fetchone()
            if row:
                if row["fingerprint"] != fingerprint:
                    raise Conflict
                return unpack(row)
            count = db.execute("SELECT count(*) FROM tickets WHERE space=?", (ticket.space,)).fetchone()[0]
            if count >= 250:
                raise Capacity
            ticket.id = f"TR-{count + 1:05d}"
            # A public sequence is local to one workspace.
            ticket.event(ticket.created, "RECEIVED", "Laporan diterima. Tara akan memeriksanya.", ticket.actor)
            ticket.version, ticket.updated = 1, ticket.created
            db.execute("""INSERT INTO tickets(id,space,actor,request_key,fingerprint,created,version,body,due)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (ticket.space + "/" + ticket.id, ticket.space, ticket.actor, key, fingerprint,
                        ticket.created, ticket.version, pack(ticket), ticket.created))
        return ticket

    def get(self, space, ticket_id):
        with connect(self.path) as db:
            return unpack(db.execute("SELECT body FROM tickets WHERE id=? AND space=?",
                                     (space + "/" + ticket_id, space)).fetchone())

    def list(self, space, actor=None):
        with connect(self.path) as db:
            return [unpack(row) for row in db.execute(
                """SELECT body FROM tickets WHERE space=? AND (? IS NULL OR actor=?)
                   ORDER BY created DESC,rowid DESC""", (space, actor, actor))]

    def lease(self):
        now = self.clock()
        with connect(self.path, write=True) as db:
            row = db.execute("""SELECT id,body FROM tickets WHERE due<=?
                                AND (lease IS NULL OR lease_until<=?) ORDER BY due,rowid LIMIT 1""",
                             (now, now)).fetchone()
            if not row:
                return None
            lease = secrets.token_hex(12)
            db.execute("UPDATE tickets SET lease=?,lease_until=? WHERE id=?", (lease, now+90, row["id"]))
        return unpack(row), lease

    def renew(self, lease):
        with connect(self.path, write=True) as db:
            return db.execute("UPDATE tickets SET lease_until=? WHERE lease=?",
                              (self.clock()+90, lease)).rowcount == 1

    def save(self, t, lease=None, *, due=None, keep=False, reserve=False, evidence=None):
        """Commit the version transition together with its schedule and any final proof."""
        now = self.clock()
        with connect(self.path, write=True) as db:
            tid = t.space + "/" + t.id
            row = db.execute("SELECT version,lease,due FROM tickets WHERE id=?", (tid,)).fetchone()
            if not row or row["version"] != t.version or (lease and row["lease"] != lease):
                raise Conflict
            if reserve:
                fresh = db.execute("INSERT OR IGNORE INTO operations VALUES(?,?,?)",
                                   (t.operation_key, tid, now)).rowcount
                t.write_attempts = fresh
                if not fresh:
                    t.note(now, "Tara", "Operasi yang sama sudah tercatat. Hanya hasilnya yang diperiksa.")
            if t.status == "CLOSED":
                if not evidence or not t.resolution_mode:
                    raise ValueError("Closing requires evidence")
                db.execute("INSERT INTO resolutions VALUES(?,?,?,?)",
                           (tid, t.resolution_mode, json.dumps(evidence), now))
            t.version += 1
            t.updated = now
            db.execute("""UPDATE tickets SET version=?,body=?,due=?,lease=?,lease_until=? WHERE id=?""",
                       (t.version, pack(t), row["due"] if keep else due, lease if keep else None,
                        now+90 if keep else None, tid))

    def evidence(self, space, ticket_id):
        with connect(self.path) as db:
            row = db.execute("SELECT body FROM resolutions WHERE ticket=?",
                             (space + "/" + ticket_id,)).fetchone()
        return json.loads(row["body"]) if row else None

    def reserved_at(self, key):
        with connect(self.path) as db:
            row = db.execute("SELECT created FROM operations WHERE key=?", (key,)).fetchone()
        return row["created"] if row else None
