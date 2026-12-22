"""The server that holds the staff site and the public pages together."""
import json
import logging
import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient

from tara import server
from tara.ai import triage
from tara.core.settings import Settings
from tara.intake import pages
from tara.server import create_app

HUB, INTAKE = "http://localhost:8080", "http://127.0.0.1:8080"
UNSERVED = {"detail": "Alamat ini tidak dilayani server Tara."}
LIVE = {"hub_origin": "https://tara.example", "intake_origin": "https://lapor.example", "secret": "s" * 40}


@pytest.fixture(autouse=True)
def dist(tmp_path, monkeypatch):
    """Small stand-ins for both builds, so that these tests run in a fresh checkout."""
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<!doctype html><title>Tara</title>", encoding="utf-8")
    (folder / "assets/index-AB12.js").write_text("1", encoding="utf-8")
    monkeypatch.setattr(server, "DIST", folder)
    widget = tmp_path / "widget"
    (widget / "assets").mkdir(parents=True)
    (widget / "assets.json").write_text(json.dumps({n: n for n in ("form.js", "form.css", "sample.js", "sample.css", "mark.svg")}))
    monkeypatch.setattr(pages, "DIST", widget)
    return folder


def build(tmp_path, background=False, **settings):
    return create_app(Settings(tmp_path / "data", **settings), background=background)


def visit(app, origin):
    return TestClient(app, base_url=origin, raise_server_exceptions=False, follow_redirects=False)


@pytest.fixture
def app(tmp_path):
    return build(tmp_path)


def test_each_site_answers_only_on_its_own_host(app):
    staff, public = visit(app, HUB), visit(app, INTAKE)
    assert staff.get("/api/session").json()["user"] is None
    assert staff.get("/").text.startswith("<!doctype html>")
    for path in ("/widget/v1.js", "/frame/pk_x", "/r/pk_x", "/intake/pk_x/seen", "/t/", "/sample/pk_x"):
        seen = staff.get(path)
        # The staff site knows none of the public pages. A bare word may open its own page, never the public one.
        assert seen.status_code == 404 or seen.text == staff.get("/").text, path
    for path in ("/", "/api/session", "/index.html", "/assets/index-AB12.js", "/api/projects"):
        assert public.get(path).status_code == 404, path
    assert public.get("/t/").status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "localhost", "localhost:8081", "127.0.0.1", "tara.example", "", "localhost:8080.evil.example"])
def test_an_unknown_host_gets_nothing(app, host):
    seen = visit(app, HUB).get("/api/session", headers={"Host": host})
    assert seen.status_code == 421 and seen.json() == UNSERVED


def test_an_impossible_file_name_opens_the_staff_page(app):
    staff = visit(app, HUB)
    for path in ("a" * 300, "a" * 3000, "a%3Cb", "a%7Cb", "a%22b"):
        assert staff.get("/" + path).text == staff.get("/").text, path[:20]
    assert staff.get("/" + "a" * 300 + ".js").status_code == 404


def test_two_host_headers_are_refused(app):
    seen = visit(app, HUB).get("/", headers=[("Host", "localhost:8080"), ("Host", "evil.example")])
    assert seen.status_code == 421


def test_health_answers_on_any_host_and_checks_the_database(app, monkeypatch, caplog):
    for host in ("localhost:8080", "127.0.0.1:8080", "healthcheck.railway.app"):
        seen = visit(app, HUB).get("/health", headers={"Host": host})
        assert seen.status_code == 200 and seen.json() == {"ok": True, "service": "tara"}

    def broken():
        raise sqlite3.OperationalError("disk I/O error at C:/secret/path")
    monkeypatch.setattr(app.ctx.db, "read", broken)
    seen = visit(app, HUB).get("/health")
    assert seen.status_code == 503 and seen.json() == {"ok": False, "service": "tara"}
    assert "secret" not in caplog.text


def test_one_address_can_serve_both_during_local_work(tmp_path):
    app = build(tmp_path, hub_origin=HUB, intake_origin=HUB)
    one = visit(app, HUB)
    assert one.get("/").status_code == 200 and one.get("/api/session").status_code == 200
    assert one.get("/t/").headers["content-type"].startswith("text/html") and "Tara</title>" not in one.get("/t/").text
    assert one.get("/tim").text == one.get("/").text     # "t" is public, "tim" is not
    with pytest.raises(ValueError):
        Settings(tmp_path, hub_origin="https://tara.example", intake_origin="https://tara.example", secret="s" * 40)


def test_headers_of_the_staff_site(app):
    staff = visit(app, HUB)
    for path in ("/", "/api/session", "/api/none", "/assets/index-AB12.js", "/assets/none.js"):
        headers = staff.get(path).headers
        assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff", path
        policy = headers["content-security-policy"]
        assert "script-src 'self';" in policy and "frame-ancestors 'none'" in policy and "strict-transport-security" not in headers
    assert "immutable" in staff.get("/assets/index-AB12.js").headers["cache-control"]
    assert "immutable" not in staff.get("/assets/none.js").headers.get("cache-control", "")
    assert staff.get("/").headers["cache-control"] == "no-cache"
    assert staff.get("/api/session").headers["cache-control"] == "private, no-store"


def test_https_adds_transport_security_on_both_sites(tmp_path):
    app = build(tmp_path, **LIVE)
    for origin, path in (("https://tara.example", "/"), ("https://lapor.example", "/t/"), ("https://lapor.example", "/none")):
        headers = visit(app, origin).get(path).headers
        assert headers["strict-transport-security"].startswith("max-age=") and headers["x-content-type-options"] == "nosniff"
    assert visit(app, "https://tara.example").get("/", headers={"Host": "tara.example:443"}).status_code == 200
    # The public pages are framed by customer sites, so they keep their own framing rules.
    assert "x-frame-options" not in visit(app, "https://lapor.example").get("/t/").headers


def test_pages_and_missing_files(app):
    staff = visit(app, HUB)
    assert staff.get("/situs/baru").text == staff.get("/").text
    for path in ("/none.js", "/assets/none.js", "/../pyproject.toml", "/%2e%2e/%2e%2e/secret.key"):
        seen = staff.get(path)
        assert seen.status_code == 404 or seen.text == staff.get("/").text, path
    assert staff.get("/none.js").json() == {"detail": "Halaman tidak ditemukan."}


def test_missing_build_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DIST", tmp_path / "none")
    seen = visit(build(tmp_path), HUB).get("/")
    assert seen.status_code == 503 and "npm run build" in seen.json()["detail"]


@pytest.mark.parametrize("origin, method, path, status", [
    (HUB, "GET", "/api/none", 404), (HUB, "POST", "/api/none", 404), (HUB, "DELETE", "/api/projects/x/none", 404),
    (HUB, "PUT", "/", 405), (INTAKE, "GET", "/none", 404), (INTAKE, "DELETE", "/t/", 405), (HUB, "PUT", "/api/session", 404)])
def test_every_error_has_the_same_shape(app, origin, method, path, status):
    seen = visit(app, origin).request(method, path)
    assert seen.status_code == status and isinstance(seen.json()["detail"], str)
    assert set(seen.json()) <= {"detail", "code"} and "Not Found" not in seen.text


def test_invalid_input_is_never_repeated(app):
    head = {"Origin": HUB}
    seen = visit(app, HUB).post("/api/login", json={"email": "budi@contoh.id", "password": ["RAHASIA-1"], "RAHASIA-2": 1}, headers=head)
    assert seen.status_code == 422 and "RAHASIA" not in seen.text and isinstance(seen.json()["detail"], str)
    seen = visit(app, HUB).post("/api/login", content=b"{RAHASIA", headers=head | {"Content-Type": "application/json"})
    assert seen.status_code in (400, 422) and "RAHASIA" not in seen.text
    seen = visit(app, INTAKE).post("/intake/receipts/read", json={"receipt": 5, "RAHASIA": 1}, headers={"Origin": INTAKE})
    assert seen.status_code == 422 and "RAHASIA" not in seen.text


def test_large_bodies_stop_early(app):
    head = {"Content-Type": "application/json"}
    assert visit(app, HUB).post("/api/login", content=b" " * 300_000, headers=head | {"Origin": HUB}).status_code == 413
    assert visit(app, INTAKE).post("/intake/receipts/read", content=b" " * 40_000, headers=head | {"Origin": INTAKE}).status_code == 413

    def endless():
        for _ in range(40):
            yield b" " * 10_000
    assert visit(app, HUB).post("/api/login", content=endless(), headers=head | {"Origin": HUB}).status_code == 413


def test_a_crash_shows_a_plain_sentence(tmp_path, monkeypatch):
    from tara.hub import views

    def crash(*args):
        raise RuntimeError("password=hunter2")
    app = build(tmp_path)
    monkeypatch.setattr(views, "session", crash)
    monkeypatch.setattr("tara.hub.accounts.may_sign_up", crash)
    seen = visit(app, HUB).get("/api/session")
    assert seen.status_code == 500 and "hunter2" not in seen.text and isinstance(seen.json()["detail"], str)


def test_websockets_are_closed(app):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect), visit(app, HUB).websocket_connect("/api/session"):
        pass


def test_workers_run_and_stop_with_the_server(tmp_path):
    app = build(tmp_path, background=True)
    before = threading.active_count()
    with app.ctx.db.write() as db:
        now = time.time()
        db.execute("INSERT INTO orgs VALUES('o','Org',1)")
        db.execute("INSERT INTO users VALUES('u','a@contoh.id','Ani',x'00',x'00',1)")
        db.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,created) VALUES('p','o','Toko','pk_1','u',1)")
        for key, status, at in (("old", "released", now - 15 * 86400), ("new", "released", now), ("new-2", "it", now)):
            db.execute("""INSERT INTO tickets(id,org_id,project_id,nonce,input_hash,receipt,message,status,released,created,updated)
                          VALUES(?,'o','p',?,'x',?,'Macet',?,?,1,?)""", (key, key, key, status, at, at))
    with TestClient(app, base_url=HUB) as client:
        for _ in range(100):
            with app.ctx.db.read() as db:
                found = dict(db.execute("SELECT id,status FROM tickets").fetchall())
            if found["old"] == "unconfirmed":
                break
            time.sleep(.05)
        assert found == {"old": "unconfirmed", "new": "released", "new-2": "it"}
        assert client.get("/health").status_code == 200 and threading.active_count() > before
    for _ in range(40):
        if threading.active_count() <= before:
            break
        time.sleep(.05)
    assert threading.active_count() <= before


def test_start_up_log_names_settings_and_no_secret(tmp_path, caplog):
    app = build(tmp_path, **LIVE, triage_route="openrouter", openrouter_key="sk-or-RAHASIA", github_client_secret="RAHASIA")
    (tmp_path / "data" / "STOP").write_text("")
    with caplog.at_level(logging.INFO, "tara"), TestClient(app, base_url="https://tara.example"):
        pass
    line = next(r.getMessage() for r in caplog.records if "Tara is ready" in r.getMessage())
    for text in ("https://tara.example", "https://lapor.example", "route openrouter", "code route off", "first account", "STOP"):
        assert text in line
    assert "RAHASIA" not in caplog.text and "s" * 40 not in caplog.text


def started(app, caplog):
    caplog.clear()
    with caplog.at_level(logging.INFO, "tara"), TestClient(app, base_url=app.ctx.settings.hub_origin):
        pass
    return [(r.levelname, r.getMessage()) for r in caplog.records if r.name == "tara"]


def test_start_up_log_warns_about_an_open_door(tmp_path, caplog):
    app = build(tmp_path, **LIVE)
    warnings = [text for level, text in started(app, caplog) if level == "WARNING"]
    assert "sign-up open for the first account" in caplog.text
    assert len(warnings) == 2 and "becomes the owner" in warnings[0] and "TARA_CLIENT_IP_HEADER" in warnings[1]
    with app.ctx.db.write() as db:
        db.execute("INSERT INTO users VALUES('u','a@contoh.id','Ani',x'00',x'00',1)")
    ready = started(build(tmp_path, **LIVE, client_ip_header="X-Real-IP"), caplog)
    assert [level for level, _ in ready] == ["INFO"] and "sign-up by invitation" in ready[0][1]
    assert [level for level, _ in started(build(tmp_path / "local"), caplog)] == ["INFO"]


def test_local_repositories_and_open_signup_exclude_each_other(tmp_path):
    with pytest.raises(ValueError, match="TARA_LOCAL_REPOS"):
        Settings(tmp_path, open_signup=True, local_repos=tmp_path)
    Settings(tmp_path, open_signup=True)
    Settings(tmp_path, local_repos=tmp_path)


@pytest.mark.parametrize("content", ["", "x" * 31])
def test_an_incomplete_key_file_stops_the_start(tmp_path, content):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/secret.key").write_text(content)
    with pytest.raises(ValueError, match="secret.key is incomplete"):
        build(tmp_path)
    (tmp_path / "data/secret.key").unlink()
    assert len(build(tmp_path).ctx.settings.signing_key()) == 64


def test_a_closed_form_tells_the_loader_that_it_opened(app):
    """The loader waits for a message that the page sends only when it knows the site's address."""
    public = visit(app, INTAKE)
    for headers, origin in (({"Referer": "https://toko.example/bayar"}, "https://toko.example"), ({}, "")):
        seen = public.get("/frame/pk_tidakada", headers=headers)
        assert seen.status_code == 403 and "Formulir laporan tidak aktif" in seen.text
        assert f"&quot;origin&quot;: &quot;{origin}&quot;" in seen.text


def test_kit_routes_exist_only_in_kit_mode(app):
    assert visit(app, HUB).get("/api/kit/state").status_code == 404
    with pytest.raises(ValueError):
        Settings("x", **LIVE, kit=True)


def test_a_question_is_not_left_open_for_ever(app):
    db, day = app.ctx.db, triage.PATIENCE
    with db.write() as c:
        c.execute("INSERT INTO orgs VALUES('o','Org',1)")
        c.execute("INSERT INTO users VALUES('u','a@contoh.id','Ani',x'00',x'00',1)")
        c.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,created) VALUES('p','o','Toko','pk_1','u',1)")
        for key, status, at in (("old", "question", 1000), ("new", "question", 1000 + day), ("it", "it", 1000)):
            c.execute("""INSERT INTO tickets(id,org_id,project_id,nonce,input_hash,receipt,message,status,question,created,updated)
                         VALUES(?,'o','p',?,'x',?,'Macet',?,'what_happened',1,?)""", (key, key, key, status, at))
        assert triage.unanswered(c, 1000 + day) == 1
        assert triage.unanswered(c, 1000 + day) == 0
        rows = {r["id"]: (r["status"], r["asked"]) for r in c.execute("SELECT * FROM tickets")}
        assert rows["old"] == ("received", 1) and rows["new"][0] == "question" and rows["it"][0] == "it"
        assert [r["ref"] for r in c.execute("SELECT * FROM jobs")] == ["old"]
        # Triage cannot ask a second time, and the reporter sees no trace of the internal note.
        assert not c.execute("SELECT 1 FROM events WHERE ticket_id='old' AND public=1").fetchone()
