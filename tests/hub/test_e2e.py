"""One report from the first sign-up to the confirmed fix, over HTTP, with the real workers and a real repository."""
import html
import json
import re
import shutil
import socket
import subprocess
import threading
import time
from uuid import uuid4

import httpx
import pytest
import uvicorn

from tara.core.settings import ROOT, Settings
from tara.intake import pages
from tara.server import create_app

SITE, PASSWORD = "https://toko.example", "kuda baterai jepit"
SIGNALS = {"page": "/bayar", "title": "Bayar", "browser": "Chrome 159 di Windows", "viewport": "1280x800", "locale": "id-ID", "release": None,
           "errors": [{"message": "TypeError: Cannot read properties of undefined (reading 'percent')",
                       "stack": "at checkout (/src/checkout.js:5:55)", "at": "2026-12-23T01:00:00Z"}], "requests": []}


def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=Uji", "-c", "user.email=uji@contoh.test", "-c", "commit.gpgsign=false",
                           "-c", "core.autocrlf=false", *args], cwd=folder, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repos" / "toko"
    shutil.copytree(ROOT / "tara/repo/sample/repo", folder)
    for file in folder.rglob("*"):
        if file.is_file():
            file.write_bytes(file.read_bytes().replace(b"\r\n", b"\n"))
    git(folder, "init", "-q", "-b", "main")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "Pertama")
    return folder


@pytest.fixture
def site(tmp_path, repo, monkeypatch):
    # The form is tested in a browser. Here only its page and token matter, so the build may be missing.
    dist = tmp_path / "widget"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets.json").write_text(json.dumps({n: n for n in ("form.js", "form.css", "sample.js", "sample.css", "mark.svg")}))
    monkeypatch.setattr(pages, "DIST", dist)
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    app = create_app(Settings(tmp_path / "data", hub_origin=f"http://localhost:{port}", intake_origin=f"http://127.0.0.1:{port}",
                              triage_route="scripted", cloud_route="scripted", local_repos=repo.parent))
    running = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
    thread = threading.Thread(target=running.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    yield app, port
    running.should_exit = True
    thread.join(10)
    assert not thread.is_alive()


class Staff:
    def __init__(self, port):
        self.origin = f"http://localhost:{port}"
        # Connects to the IPv4 listener directly: localhost may resolve to ::1 first.
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{port}/api", timeout=20,
                                 headers={"Host": f"localhost:{port}", "Origin": self.origin})
        self.cookie, self.csrf = "", ""

    def __call__(self, method, path, body=None, status=200):
        headers = {"X-CSRF-Token": self.csrf, "Cookie": self.cookie}
        seen = self.http.request(method, path.lstrip("/"), json=None if method == "GET" else body or {}, headers=headers)
        assert seen.status_code == status, (path, seen.status_code, seen.text)
        if "set-cookie" in seen.headers:
            self.cookie = seen.headers["set-cookie"].split(";")[0]
            self.csrf = seen.json()["csrf"]
        return seen.json() if "json" in seen.headers["content-type"] else seen


class Public:
    def __init__(self, port):
        self.origin = f"http://127.0.0.1:{port}"
        self.http = httpx.Client(base_url=self.origin, timeout=20, headers={"Origin": self.origin})

    def token(self, key, referer=SITE):
        page = self.http.get("/frame/" + key, headers={"Referer": referer + "/bayar"})
        assert page.status_code == 200 and f"frame-ancestors {SITE}" in page.headers["content-security-policy"]
        return json.loads(html.unescape(re.search(r'data-boot="([^"]*)"', page.text)[1]))["token"]

    def __call__(self, path, body, status=200):
        seen = self.http.post("/intake/" + path, json=body)
        assert seen.status_code == status, (path, seen.status_code, seen.text)
        return seen.json()


def until(ask, ready, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = ask()
        if ready(value):
            return value
        time.sleep(.1)
    raise AssertionError(value)


def test_from_sign_up_to_confirmed(site, repo, tmp_path):
    app, port = site
    staff, public = Staff(port), Public(port)
    me = staff("POST", "/signup", {"email": "ani@contoh.id", "password": PASSWORD, "name": "Ani", "org": "Toko Ani"})
    assert me["role"] == "owner" and me["models"]["cloud"] == "scripted"
    project = staff("POST", "/projects", {"name": "Toko", "origin": SITE})
    path, key = "/projects/" + project["id"], project["site_key"]
    assert project["snippet"].startswith(f'<script src="{public.origin}/widget/v1.js" data-site="{key}"')

    # The site is seen, then two people report the same failure.
    token = public.token(key)
    public(key + "/seen", {"token": token})
    install = staff("GET", path + "/install")
    assert install["script"]["ok"] and install["origin"]["ok"] and not install["report"]["ok"]
    report = lambda text: public(key + "/reports", {"token": token, "nonce": uuid4().hex, "message": text, "signals": SIGNALS}, 201)
    first = report("Tombol bayar tidak bisa ditekan")
    read = lambda sent: public("receipts/read", {"receipt": sent["receipt"]})
    until(lambda: read(first), lambda t: t["status"] == "code")
    second = report("Bayar macet terus")
    until(lambda: read(second), lambda t: t["status"] == "code")
    tickets = [staff("GET", "/tickets/" + sent["ticket"]["id"]) for sent in (first, second)]
    problem = tickets[0]["problem_id"]
    assert problem and problem == tickets[1]["problem_id"]
    page = lambda: staff("GET", "/problems/" + problem)
    assert page()["reports"] == 2 and page()["status"] == "open" and not page()["can_analyse"]["ok"]
    assert staff("GET", path + "/install")["report"]["ok"]

    # Code access, then an analysis that is sent back with a reason.
    staff("POST", path + "/repo/local", {"path": "../data", "branch": "main"}, 422)
    staff("POST", path + "/repo/local", {"path": "toko", "branch": "main"})
    assert staff("PATCH", path, {"code_access": "cloud"})["code_access"] == "cloud"

    def analyse():
        staff("POST", f"/problems/{problem}/analyse", {"instruction": "Lihat bagian voucher"})
        done = until(page, lambda p: p["job"]["state"] not in ("queued", "running"))
        assert done["status"] == "proposed" and done["proposal"]["scripted"], done["job"]
        return done["proposal"]
    exact = lambda p: {"diff_hash": p["diff_hash"], "base_commit": p["base_commit"]}
    head, rejected = git(repo, "rev-parse", "HEAD"), analyse()
    assert rejected["base_commit"] == head and [f["path"] for f in rejected["files"]] == ["src/checkout.js"]
    assert staff("GET", "/proposals")[0]["id"] == rejected["id"]
    staff("POST", f"/proposals/{rejected['id']}/reject", {"reason": "Cek juga voucher lama"})
    assert page()["status"] == "open" and staff("GET", "/proposals") == []
    staff("POST", f"/proposals/{rejected['id']}/approve", exact(rejected), 409)

    # A colleague changes the same file while the second proposal waits.
    late = analyse()
    file = repo / "src/checkout.js"
    file.write_bytes(file.read_bytes() + b"// dibaca ulang\n")
    git(repo, "commit", "-qam", "Catatan")
    assert staff("POST", f"/proposals/{late['id']}/approve", exact(late), 409)["code"] == "stale"
    assert page()["status"] == "open" and [p["state"] for p in page()["history"]] == ["stale", "rejected"]

    good = analyse()
    staff("POST", f"/proposals/{good['id']}/approve", exact(late), 409)
    staff("GET", f"/proposals/{good['id']}/patch", status=409)
    assert staff("POST", f"/proposals/{good['id']}/approve", exact(good))["state"] == "approved"
    assert page()["status"] == "fixing" and read(first)["status"] == "fixing"
    assert git(repo, "status", "--porcelain") == "", "Tara must never write to the repository"
    patch = tmp_path / "fix.patch"
    patch.write_bytes(staff("GET", f"/proposals/{good['id']}/patch").content)
    git(repo, "apply", "--check", str(patch))
    git(repo, "apply", str(patch))
    assert "cart.voucher?.percent" in file.read_text(encoding="utf-8")
    git(repo, "commit", "-qam", "Perbaikan")

    # Released, still broken for one person, released again and confirmed.
    staff("POST", f"/problems/{problem}/release", {"version": "2.3.1"})
    waiting = read(first)
    assert waiting["status"] == "released" and waiting["can_confirm"]
    public("receipts/confirm", {"receipt": first["receipt"], "works": False, "detail": "Masih sama"})
    assert page()["status"] == "open" and page()["regressions"] == 1 and read(first)["status"] == "code"
    staff("POST", f"/problems/{problem}/release", {})
    public("receipts/confirm", {"receipt": first["receipt"], "works": True})
    assert read(first)["status"] == "verified" and page()["status"] == "verified"
    public("receipts/confirm", {"receipt": first["receipt"], "works": True}, 409)

    # What reached the reporter, and what the audit kept.
    shown = json.dumps(read(first))
    for hidden in ("checkout.js", "voucher", problem, good["id"], "Ani\"", "ani@contoh.id"):
        assert hidden not in shown.replace('"contact_name": "Ani"', ""), hidden
    audit = " ".join(row["action"] for row in staff("GET", "/activity")["items"])
    for word in ("approve", "reject", "code", "release"):
        assert word in audit, (word, audit)
    with app.ctx.db.read() as db:
        assert db.execute("SELECT count(*) FROM jobs WHERE state NOT IN ('done')").fetchone()[0] == 0


def test_a_model_that_is_down_keeps_the_report(site):
    app, port = site
    staff, public = Staff(port), Public(port)
    staff("POST", "/signup", {"email": "ani@contoh.id", "password": PASSWORD, "name": "Ani", "org": "Toko Ani"})
    key = staff("POST", "/projects", {"name": "Toko", "origin": SITE})["site_key"]
    app.ctx.models.down = True
    sent = public(key + "/reports", {"token": public.token(key), "nonce": uuid4().hex, "message": "Kenapa nama saya salah tulis di profil?"}, 201)
    ticket = until(lambda: public("receipts/read", {"receipt": sent["receipt"]}), lambda t: t["status"] != "received")
    assert ticket["status"] == "it" and "model" not in json.dumps(ticket).lower()


def test_an_address_that_is_not_listed_gets_no_token(site):
    _, port = site
    staff, public = Staff(port), Public(port)
    staff("POST", "/signup", {"email": "ani@contoh.id", "password": PASSWORD, "name": "Ani", "org": "Toko Ani"})
    project = staff("POST", "/projects", {"name": "Toko", "origin": SITE})
    page = public.http.get("/frame/" + project["site_key"], headers={"Referer": "https://salinan.example/"})
    assert "data-boot" not in page.text or '"token"' not in html.unescape(page.text)
    assert staff("GET", f"/projects/{project['id']}/install")["refused"]["origin"] == "https://salinan.example"
