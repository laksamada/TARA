"""Shared set-up for the hub API tests. Holds no tests itself."""
import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tara.core import flow
from tara.core.context import Context
from tara.core.db import Database, pack
from tara.core.settings import Settings
from tara.core.web import digest, token
from tara.hub import accounts
from tara.hub.api import build
from tara.hub.projects import create as create_project

HUB = "http://localhost:8080"
PASSWORD = "kuda baterai jepit"
HASH = (b"salt", accounts.scramble(PASSWORD, b"salt"))
DIFF = "--- a/src/checkout.js\n+++ b/src/checkout.js\n@@ -1,3 +1,3 @@\n const a = 1\n-const total = cart.sum\n+const total = cart.total\n const b = 2\n"
SECRET = "SANGAT-RAHASIA"


class FakeSource:
    def __init__(self, world, project_id):
        self.world, self.project_id = world, project_id

    def blobs(self, paths):
        # Approval must not hold the write lock while it talks to a repository.
        with self.world.db.write():
            pass
        self.world.asked.append((self.project_id, list(paths)))
        if self.world.broken:
            raise RuntimeError("https://token@github.example")
        if self.world.meanwhile:
            self.world.meanwhile()
        return "head2", {path: self.world.blobs.get(path) for path in paths}


class FakeGitHub:
    """`accounts` holds the repositories of each installation that this person may see."""
    def __init__(self):
        self.calls, self.accounts = [], {55: [{"id": 7, "name": "toko/web", "branch": "main", "installation": 55}]}

    def authorize_url(self, state):
        return "https://github.com/login/oauth/authorize?state=" + state

    def install_url(self, state):
        return "https://github.com/apps/tara/installations/new?state=" + state

    def installation_repos(self, code, installation_id=None):
        self.calls.append((code, installation_id))
        if code != "good" or installation_id and installation_id not in self.accounts:
            raise PermissionError("not yours")
        return [repo for key, repos in self.accounts.items() if installation_id in (None, key) for repo in repos]

    def source(self, installation_id, repo_id, branch):
        self.calls.append(("source", installation_id, repo_id, branch))

        class Branch:
            def blobs(self, paths):
                if branch != "develop":
                    raise LookupError(branch)
                return "head", {}
        return Branch()


class Person(TestClient):
    """A browser with a session cookie, the right origin and the CSRF token."""
    def __init__(self, world, user_id=None, name=None, csrf=None):
        super().__init__(world.app, base_url=HUB, follow_redirects=False)
        self.world, self.user_id, self.name = world, user_id, name
        self.headers.update({"Origin": HUB, "Content-Type": "application/json"})
        if csrf:
            self.headers["X-CSRF-Token"] = csrf

    def call(self, method, path, body=None):
        return self.request(method, "/api" + path, json={} if body is None and method != "GET" else body)

    def ok(self, method, path, body=None):
        response = self.call(method, path, body)
        assert response.status_code == 200, response.text
        return response.json()

    def no(self, status, method, path, body=None):
        response = self.call(method, path, body)
        assert response.status_code == status, response.text
        assert response.headers["cache-control"] == "private, no-store"
        return response.json()


class World:
    def __init__(self, path, **settings):
        self.now = 1_800_000_000.0
        self.settings = Settings(path, **{"cloud_route": "scripted", "github_app_id": "1", "github_slug": "tara",
                                          "github_client_id": "x", "github_client_secret": "y",
                                          "github_key_file": path / "none.pem", **settings})
        self.db = Database(self.settings.database)
        self.blobs, self.asked, self.broken, self.meanwhile = {"src/checkout.js": "blob1"}, [], False, None
        self.github = FakeGitHub()
        self.ctx = Context(self.settings, self.db, lambda: self.now, None, lambda ctx, key: FakeSource(self, key), self.github)
        self.router = build(self.ctx)
        self.app = FastAPI()
        self.app.include_router(self.router)

    def guest(self):
        return Person(self)

    def org(self, key):
        with self.db.write() as db:
            db.execute("INSERT INTO orgs VALUES(?,?,1)", (key, "Org " + key))
        return key

    def user(self, org, name, role, projects=None):
        key = "US-" + name
        with self.db.write() as db:
            db.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?,?,1)", (key, name.lower() + "@contoh.id", name, *HASH))
            db.execute("INSERT INTO memberships VALUES(?,?,?,?,?)",
                       (org, key, role, None if projects is None else pack(projects), self.now))
        return self.sign_in(org, name)

    def sign_in(self, org, name, reauth=900):
        value, csrf = token(), token()
        with self.db.write() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,?)",
                       (digest(value), "US-" + name, org, csrf, self.now, self.now + accounts.SESSION, self.now + reauth))
        person = Person(self, "US-" + name, name, csrf)
        person.cookies.set("tara_hub", value, domain="localhost.local", path="/api")
        return person

    def project(self, org, owner, name="Toko Ani", access="off", repo=False):
        with self.db.write() as db:
            key = create_project(db, self.now, org, owner.user_id, name, "https://toko.example")
            if repo:
                db.execute("INSERT INTO repos VALUES(?,'local',NULL,NULL,'toko','main',?,1)", (key, owner.user_id))
            db.execute("UPDATE projects SET code_access=? WHERE id=?", (access, key))
        return key

    def ticket(self, org, project, key, *, status="it", signature=None, message="Tombol bayar macet", **extra):
        self.now += 1
        values = dict(id=key, org_id=org, project_id=project, nonce=key, input_hash="x", receipt=key, message=message,
                      status=status, created=self.now, updated=self.now, **extra)
        data = {"title": "Bayar", "browser": "Chrome", "viewport": "1x1", "locale": "id", "release": None,
                "errors": [{"message": "TypeError", "stack": "at pay " + SECRET, "at": "2026-12-23T00:00:00Z"}],
                "requests": [{"method": "POST", "path": "/api/pay", "status": 500, "at": "2026-12-23T00:00:00Z"}]}
        with self.db.write() as db:
            db.execute(f"INSERT INTO tickets({','.join(values)}) VALUES({','.join('?' * len(values))})", [*values.values()])
            db.execute("INSERT INTO signals VALUES(?,?,?,?)", (key, "/bayar", pack(data), signature))
        return key

    def problem(self, org, project, ticket, title="Judul " + SECRET):
        with self.db.write() as db:
            return flow.to_problem(db, self.now, db.execute("SELECT * FROM tickets WHERE id=?", (ticket,)).fetchone(),
                                   title=title)

    def proposal(self, org, project, problem, key="PR-1", diff=DIFF, base="c0ffee"):
        made = hashlib.sha256((base + "\n" + diff).encode()).hexdigest()
        files = [{"path": "src/checkout.js", "added": 1, "removed": 1, "sensitive": False}]
        with self.db.write() as db:
            db.execute("""INSERT INTO proposals(id,org_id,project_id,problem_id,job_id,summary,reason,confidence,base_commit,
                branch,diff,diff_hash,blobs,files,citations,tests,files_read,model,processor,created)
                VALUES(?,?,?,?,'JB-0',?,'Alasan','high',?,'main',?,?,?,?,'[]','[]','[]','m','p',?)""",
                       (key, org, project, problem, "Ringkas " + SECRET, base, diff, made,
                        pack({"src/checkout.js": "blob1"}), pack(files), self.now))
            db.execute("UPDATE problems SET status='proposed' WHERE id=?", (problem,))
        return {"diff_hash": made, "base_commit": base}

    def one(self, sql, *values):
        with self.db.read() as db:
            row = db.execute(sql, values).fetchone()
        return row[0] if row and len(row) == 1 else row

    def run(self, sql, *values):
        with self.db.write() as db:
            db.execute(sql, values)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def shop(world):
    """One organisation with every role, a project with code access and a proposed fix."""
    org = world.org("A")
    world.owner = world.user(org, "Ani", "owner")
    world.dev = world.user(org, "Budi", "developer")
    world.it = world.user(org, "Citra", "it")
    world.p = world.project(org, world.owner, access="cloud", repo=True)
    world.t = world.ticket(org, world.p, "TK-1")
    world.pb = world.problem(org, world.p, world.t)
    world.exact = world.proposal(org, world.p, world.pb)
    return world
