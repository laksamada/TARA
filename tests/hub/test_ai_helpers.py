"""Shared pieces for the model-layer tests: a temporary hub, a stand-in model and a real loopback server."""
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pydantic import BaseModel, ConfigDict

from tara.ai import triage
from tara.ai.base import Chat
from tara.ai.models import Models
from tara.core import flow, jobs
from tara.core.context import Context
from tara.core.db import Database, pack
from tara.core.settings import Settings

NOW = 1_800_000_000.0       # 2027-01-15 08:00 UTC


class Small(BaseModel):
    model_config = ConfigDict(extra="forbid")
    word: str


def answer(content, model, **extra):
    """An OpenAI-shaped reply."""
    text = content if isinstance(content, str) or content is None else json.dumps(content)
    return {"model": model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30}, **extra}


class Fake(Chat):
    """A paid route that records what it was sent and returns a prepared reply or error."""
    name, processor, model, answers, price = "openrouter", "Model uji", "fake", frozenset({"fake"}), (0.10, 0.80)

    def __init__(self, reply):
        self.reply, self.bodies = reply, []

    def send(self, body, limits):
        self.bodies.append(body)
        self.limits = limits
        value = self.reply(json.loads(body)) if callable(self.reply) else self.reply
        if isinstance(value, Exception):
            raise value
        return value if "choices" in value else answer(value, "fake", usage={"cost": 0.0001})

    @property
    def data(self):
        return json.loads(json.loads(self.bodies[-1])["messages"][1]["content"])


class Hub:
    """One organisation, one project and helpers that move time and tickets."""
    def __init__(self, path, reply=None, **settings):
        self.settings = Settings(data=path, **settings)
        self.db, self.now = Database(path / "hub.db"), NOW
        self.models = Models(self.settings, self.db, lambda: self.now)
        self.fake = Fake(reply) if reply is not None else None
        if self.fake:
            self.models.triage = lambda: self.fake
        self.ctx = Context(self.settings, self.db, lambda: self.now, self.models)
        with self.db.write() as db:
            db.execute("INSERT INTO orgs VALUES('o','Org',1)")
            db.execute("INSERT INTO users VALUES('u','a@b.co','Ani',x'00',x'00',1)")
            for key in ("p", "q"):
                db.execute("""INSERT INTO projects(id,org_id,name,site_key,contact_id,created)
                              VALUES(?,'o','Toko',?,'u',1)""", (key, "pk" + key))

    def rows(self, sql, *values):
        with self.db.read() as db:
            return [dict(row) for row in db.execute(sql, values)]

    def run(self, sql, *values):
        with self.db.write() as db:
            db.execute(sql, values)

    def note(self, key, title, body, project="p"):
        self.run("INSERT INTO notes VALUES(?,?,?,?,1)", key, project, title, body)

    def ticket(self, key, message="Tombol bayar tidak bereaksi waktu ditekan", signals=None, project="p"):
        with self.db.write() as db:
            db.execute("""INSERT INTO tickets(id,org_id,project_id,nonce,input_hash,receipt,message,created,updated)
                          VALUES(?,'o',?,?,'x',?,?,?,?)""", (key, project, key, key, message, self.now, self.now))
            if signals is not None:
                db.execute("INSERT INTO signals(ticket_id,page,data) VALUES(?,?,?)",
                           (key, signals.get("page"), pack({"page": "", "errors": [], "requests": [], **signals})))
            flow.enqueue(db, self.now, "triage", key, "o", project)

    def work(self):
        return jobs.work(self.db, "triage", lambda: self.now, lambda job: triage.handle(self.ctx, job), triage.failed)

    def triage(self, key, *args, **kwargs):
        self.ticket(key, *args, **kwargs)
        assert self.work()
        return self.rows("SELECT * FROM tickets WHERE id=?", key)[0]


def failure(status, path="/api/pesanan", method="POST"):
    return {"method": method, "path": path, "status": status, "at": "2027-01-15T08:00:00.000Z"}


def error(message, stack=None):
    return {"message": message, "stack": stack, "at": "2027-01-15T08:00:00.000Z"}


def choice(outcome="it", **extra):
    return {"outcome": outcome, "note": None, "question": None, "title": "Tombol bayar tidak bereaksi",
            "reason": "Pelapor menekan tombol dan tidak ada yang terjadi.", "same_as": None, **extra}


@contextmanager
def server(reply, models=("qwen4-35b-a3b",), status=200):
    """A small OpenAI-compatible server on loopback. reply is a value or a function of the request."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, value):
            raw = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._send(200, {"object": "list", "data": [{"id": name} for name in models]})

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            seen.append({"path": self.path, "headers": dict(self.headers), "raw": raw, "body": json.loads(raw)})
            self._send(status, reply(seen[-1]["body"]) if callable(reply) else reply)

    web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{web.server_port}/v1", seen
    finally:
        web.shutdown()
        web.server_close()
