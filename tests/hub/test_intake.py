import base64
import hashlib
import hmac
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tara.core import flow
from tara.core.context import Context
from tara.core.db import Database
from tara.core.settings import Settings
from tara.core.web import digest, read_frame, sign_frame
from tara.intake import api, pages, sample
from tara.intake.reports import receipt_for

INTAKE, SHOP = "http://127.0.0.1:8080", "https://toko.example"
SECRET, KEY = "s" * 40, "k" * 40
NONCE = "nonce-0123456789abcdef"


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def hub(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    names = {name: name.replace(".", "-ABCDEF12.") for name in ("form.js", "form.css", "sample.js", "sample.css", "mark.svg")}
    for name in names.values():
        (dist / "assets" / name).write_text("/* asset */")
    (dist / "assets.json").write_text(json.dumps(names))
    for name in ("v1.js", "1.0.0.js", "integrity.json"):
        (dist / name).write_text("{}")
    monkeypatch.setattr(pages, "DIST", dist)
    return Hub(tmp_path)


class Hub:
    def __init__(self, folder):
        self.clock = Clock()
        self.db = Database(folder / "hub.db")
        self.settings = Settings(data=folder, intake_origin=INTAKE, secret=KEY)
        self.ctx = Context(self.settings, self.db, self.clock)
        with self.db.write() as db:
            db.execute("INSERT INTO orgs VALUES('o','Org',1)")
            db.execute("INSERT INTO users VALUES('u','rina@kantor.example','Rina',x'00',x'00',1)")
            for key, name in (("a", "Toko <A>"), ("b", "Kantor B")):
                db.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,created) VALUES(?,'o',?,?,'u',1)",
                           (key, name, "pk_" + key))
            db.execute("INSERT INTO origins VALUES('a',?,0)", (SHOP,))
            db.execute("INSERT INTO origins VALUES('a','http://localhost:5101',1)")
            db.execute("INSERT INTO origins VALUES('b','https://kantor.example',0)")
        app = FastAPI()
        app.include_router(api.build(self.ctx))
        self.web = TestClient(app, base_url=INTAKE)

    def sql(self, query, *values):
        with self.db.write() as db:
            return [dict(row) for row in db.execute(query, values).fetchall()]

    def one(self, query, *values):
        return next(iter(self.sql(query, *values)), None)

    def token(self, key="pk_a", origin=SHOP):
        return sign_frame(KEY.encode(), key, origin, self.clock())

    def post(self, path, body, **headers):
        return self.web.post("/intake/" + path, json=body, headers={"Origin": INTAKE, **headers})

    def report(self, key="pk_a", nonce=NONCE, message="Tombol bayar tidak jalan", origin=SHOP, **extra):
        body = {"token": self.token(key, origin), "nonce": nonce, "message": message, **extra}
        return self.post(key + "/reports", body)

    def sent(self, **extra):
        answer = self.report(**extra)
        assert answer.status_code == 201, answer.text
        return answer.json()["receipt"], answer.json()["ticket"]

    def status(self, ticket, status, **extra):
        with self.db.write() as db:
            flow.set_ticket(db, self.clock(), ticket, status, **extra)

    def jobs(self):
        return self.sql("SELECT * FROM jobs ORDER BY rowid")


def jwt(secret=SECRET, head=None, **claims):
    now = Clock.now
    part = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    body = part(head or {"alg": "HS256"}) + "." + part({"aud": "pk_a", "sub": "77", "iat": now, "exp": now + 300, **claims})
    return body + "." + base64.urlsafe_b64encode(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()


def boot(response):
    import html
    return json.loads(html.unescape(re.search(r'data-boot="([^"]*)"', response.text)[1]))


def signals(**extra):
    return {"page": "/bayar", "title": "Bayar", "browser": "Chrome 140 di Windows", "viewport": "1280x720", "locale": "id-ID",
            "release": None, "errors": [], "requests": [], **extra}


AT = "2026-12-23T10:00:00.000Z"


# Pages

def test_frame_lists_origins_and_carries_a_token_for_the_origin_the_server_saw(hub):
    page = hub.web.get("/frame/pk_a", headers={"Referer": SHOP + "/"})
    assert page.status_code == 200
    policy = page.headers["content-security-policy"]
    assert f"frame-ancestors {SHOP} http://localhost:5101" in policy and "script-src 'self';" in policy
    assert "unsafe" not in policy and "default-src 'none'" in policy
    assert page.headers["cache-control"] == "no-store" and page.headers["referrer-policy"] == "no-referrer"
    assert "set-cookie" not in page.headers
    data = boot(page)
    assert data["origin"] == SHOP and data["site"] == "Toko <A>" and "Toko <A>" not in page.text
    assert read_frame(KEY.encode(), data["token"], "pk_a", hub.clock()) == SHOP
    # No inline script: every script element has a source.
    assert all("src=" in tag for tag in re.findall(r"<script[^>]*>", page.text))


def test_unlisted_origin_is_recorded_and_gets_no_form(hub):
    page = hub.web.get("/frame/pk_a", headers={"Referer": "https://asing.example/toko?x=1"})
    assert page.status_code == 403 and "<form" not in page.text and "token" not in boot(page)
    assert page.headers["content-security-policy"].endswith("frame-ancestors *")
    row = hub.one("SELECT * FROM installs")
    assert row["refused_origin"] == "https://asing.example" and row["refused_at"] == hub.clock() and row["origin_at"] is None
    # Another project's address is as foreign as any other.
    assert hub.web.get("/frame/pk_a", headers={"Referer": "https://kantor.example/"}).status_code == 403


@pytest.mark.parametrize("referer", [None, "", "null", "about:blank", "https://", "javascript:alert(1)", "https://a b/", "http://[::1", "x" * 5000])
def test_missing_or_broken_referer_never_reaches_the_form(hub, referer):
    page = hub.web.get("/frame/pk_a", headers={} if referer is None else {"Referer": referer})
    assert page.status_code == 403 and "/r/pk_a" in page.text and hub.one("SELECT * FROM installs") is None


def test_disabled_and_unknown_keys_look_the_same(hub):
    hub.sql("UPDATE projects SET key_active=0 WHERE id='a'")
    for path in ("/frame/%s", "/r/%s"):
        off, unknown = (hub.web.get(path % key, headers={"Referer": SHOP}) for key in ("pk_a", "pk_none"))
        assert off.status_code == unknown.status_code == 403 and off.text == unknown.text
    assert hub.report().status_code == 403 and hub.report("pk_none").status_code == 403
    assert not hub.sql("SELECT * FROM tickets")


def test_hosted_page_cannot_be_framed_and_escapes_the_site_name(hub):
    page = hub.web.get("/r/pk_a")
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"] and "<A>" not in page.text
    assert read_frame(KEY.encode(), boot(page)["token"], "pk_a", hub.clock()) == "hosted"
    assert hub.web.get("/t/").status_code == 200


def test_scripts_are_public_and_only_known_names_are_served(hub):
    stable, fixed = hub.web.get("/widget/v1.js"), hub.web.get("/widget/1.0.0.js")
    assert stable.headers["cache-control"] == "no-store" and "immutable" in fixed.headers["cache-control"]
    assert fixed.headers["access-control-allow-origin"] == "*" and fixed.headers["x-content-type-options"] == "nosniff"
    assert "immutable" in hub.web.get("/widget/assets/form-ABCDEF12.js").headers["cache-control"]
    assert hub.web.get("/widget/integrity.json").status_code == 200
    for name in ("9.9.9.js", "assets.json", "v2.js", "assets/form.js", "assets/..%2Fassets.json", "..%5C..%5Cpackage.json", "v1.js%00"):
        assert hub.web.get("/widget/" + name).status_code == 404, name


def test_missing_build_is_explained(hub, monkeypatch, tmp_path):
    monkeypatch.setattr(pages, "DIST", tmp_path / "none")
    assert hub.web.get("/r/pk_a").status_code == 503 and hub.web.get("/widget/v1.js").status_code == 404


def test_sample_page_serves_the_bug_until_a_fix_is_released(hub, monkeypatch, tmp_path):
    for name in ("repo/src", "fixed"):
        (tmp_path / "sample" / name).mkdir(parents=True)
        (tmp_path / "sample" / name / "checkout.js").write_text("// " + name)
    monkeypatch.setattr(sample, "SAMPLE", tmp_path / "sample")
    assert hub.web.get("/sample/pk_a").status_code == 404 and hub.web.get("/sample/pk_a/checkout.js").status_code == 404
    hub.sql("UPDATE projects SET sample=1 WHERE id='a'")
    page = hub.web.get("/sample/pk_a")
    assert page.status_code == 200 and 'data-site="pk_a"' in page.text and "frame-src 'self'" in page.headers["content-security-policy"]
    assert hub.web.get("/frame/pk_a", headers={"Referer": INTAKE + "/"}).status_code == 200
    assert hub.web.get("/frame/pk_b", headers={"Referer": INTAKE + "/"}).status_code == 403
    hub.sql("INSERT INTO problems(id,org_id,project_id,title,created,updated) VALUES('p','o','a','x',1,1)")
    for status, text in (("open", "// repo/src"), ("fixing", "// repo/src"), ("released", "// fixed"), ("verified", "// fixed")):
        hub.sql("UPDATE problems SET status=?", status)
        assert hub.web.get("/sample/pk_a/checkout.js").text == text


# Submitting

def test_report_is_saved_with_a_job_and_only_a_receipt_digest(hub):
    receipt, ticket = hub.sent(contact="budi@contoh.id", name="Budi", signals=signals())
    row = hub.one("SELECT * FROM tickets")
    assert row["receipt"] == digest(receipt) and receipt not in str(row) and row["status"] == "received"
    assert (row["contact"], row["reporter_name"], row["reporter_sub"]) == ("budi@contoh.id", "Budi", None)
    assert [(j["kind"], j["ref"], j["state"]) for j in hub.jobs()] == [("triage", ticket["id"], "queued")]
    assert hub.one("SELECT report_at FROM installs")["report_at"] == hub.clock()
    assert set(ticket) == {"id", "site", "message", "masked", "status", "label", "answer", "contact_name", "question", "can_confirm",
                           "replies", "test", "created_at", "updated_at"}
    assert ticket["label"] == "Diterima" and ticket["answer"] == flow.ANSWERS["received"] and ticket["replies"] == []


def test_retry_returns_the_same_report_and_changed_words_do_not(hub):
    first = hub.sent(signals=signals())
    assert hub.sent(signals=signals(viewport="100x100")) == first
    assert len(hub.sql("SELECT * FROM tickets")) == len(hub.jobs()) == 1
    changed = hub.report(message="Hal lain rusak")
    assert changed.status_code == 409 and changed.json()["code"] == "nonce"
    # The same nonce in another project is a different report with a different receipt.
    other = hub.report("pk_b", origin="https://kantor.example").json()
    assert other["receipt"] != first[0] and other["ticket"]["id"] != first[1]["id"]


def test_simultaneous_retries_store_one_report(hub):
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: hub.report().json()["receipt"], range(8)))
    assert len(set(answers)) == 1 and len(hub.sql("SELECT * FROM tickets")) == 1


def test_private_text_is_masked_and_only_masks_are_refused(hub):
    _, ticket = hub.sent(message="Akun budi@contoh.id gagal, password: rahasia123")
    assert ticket["masked"] == ["email", "rahasia"] and "budi" not in ticket["message"] and "rahasia123" not in ticket["message"]
    refused = hub.report(nonce="n" * 20, message="budi@contoh.id")
    assert refused.status_code == 422 and len(hub.sql("SELECT * FROM tickets")) == 1


@pytest.mark.parametrize("change", [
    {"message": "ab"}, {"message": " \u200b\n "}, {"message": "x" * 2001}, {"message": 7}, {"message": None}, {"nonce": "short"},
    {"nonce": "a" * 65}, {"nonce": "../../../etc/passwd.."}, {"contact": "x" * 121}, {"unknown": 1}, {"test": "true"}])
def test_malformed_reports_are_refused_with_a_sentence(hub, change):
    answer = hub.report(**change)
    assert answer.status_code == 422 and isinstance(answer.json()["detail"], str)
    assert not hub.sql("SELECT * FROM tickets") and not hub.jobs()


FAILED = {"method": "POST", "path": "/api/pay", "status": 500, "at": AT}


@pytest.mark.parametrize("change", [
    {"cookies": "a=b"}, {"viewport": "1;2"}, {"viewport": 7}, {"locale": "en-US@posix"}, {"locale": "en_US"}, {"title": "x" * 201},
    {"errors": "banyak"}, {"errors": [{"message": "x" * 301, "stack": None, "at": AT}]}, {"errors": [{"message": "x", "at": "kemarin"}]},
    {"errors": [{"message": "x", "at": AT, "headers": {}}]}, {"requests": [{**FAILED, "status": 999}, FAILED]},
    {"requests": [{**FAILED, "method": "get /"}, FAILED]}, {"requests": [{**FAILED, "status": "500"}, None, FAILED]}])
def test_an_odd_technical_detail_is_left_out_and_the_report_kept(hub, change):
    hub.sent(signals=signals(**{"requests": [FAILED], **change}))
    row = hub.one("SELECT * FROM signals")
    data = json.loads(row["data"])
    assert data["requests"] == [FAILED] and data["errors"] == [] and data["page"] == "/bayar"
    assert not {"a=b", "1;2", "posix", "en_US", "headers", "kemarin"} & set(re.findall(r"[\w=;]+", row["data"]))


@pytest.mark.parametrize("value", ["x", 7, []])
def test_unreadable_details_are_dropped_as_a_whole(hub, value):
    hub.sent(signals=value)
    assert not hub.sql("SELECT * FROM signals")


def test_layout_notices_are_not_errors(hub):
    notice = {"message": "ResizeObserver loop completed with undelivered notifications.", "stack": None, "at": AT}
    hub.sent(signals=signals(errors=[notice, {"message": "TypeError: x", "stack": None, "at": AT}, notice]))
    hub.sent(nonce="2" * 20, signals=signals(errors=[notice]))
    rows = hub.sql("SELECT * FROM signals ORDER BY rowid")
    assert [[e["message"] for e in json.loads(r["data"])["errors"]] for r in rows] == [["TypeError: x"], []]
    assert [r["signature"] for r in rows] == ["TypeError: x @ /bayar", None]


def test_transport_rules(hub):
    body = {"token": hub.token(), "nonce": NONCE, "message": "rusak sekali"}
    send = lambda **k: hub.web.post("/intake/pk_a/reports", **k)
    assert send(json=body).status_code == 403                                             # no Origin at all
    assert send(json=body, headers={"Origin": SHOP}).status_code == 403
    assert send(json=body, headers={"Origin": INTAKE, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert send(content=json.dumps(body), headers={"Origin": INTAKE, "Content-Type": "text/plain"}).status_code == 415
    big = send(content=b'{"message":"' + b"x" * 33000 + b'"}', headers={"Origin": INTAKE, "Content-Type": "application/json"})
    assert big.status_code == 413 and "access-control-allow-origin" not in big.headers
    for broken in (b"", b"[" * 30000, b"\xff\xfe", b"null", b'{"message":"\\ud800"}'):
        assert send(content=broken, headers={"Origin": INTAKE, "Content-Type": "application/json"}).status_code == 422
    assert hub.web.options("/intake/pk_a/reports", headers={"Origin": SHOP}).status_code == 405


def test_token_must_match_the_site_and_the_time(hub):
    wrong = [hub.token("pk_b"), sign_frame(b"other" * 9, "pk_a", SHOP, hub.clock()), "", "a.b", hub.token()[:-2]]
    for token in wrong:
        answer = hub.post("pk_a/reports", {"token": token, "nonce": NONCE, "message": "rusak"})
        assert answer.status_code == 403 and answer.json()["code"] == "frame"
    old = hub.token()
    hub.clock.now += 7201
    assert hub.post("pk_a/reports", {"token": old, "nonce": NONCE, "message": "rusak"}).status_code == 403


# Limits

def test_address_limit_leaves_other_projects_alone_and_retries_free(hub):
    codes = [hub.report(nonce=f"{n:020}").status_code for n in range(12)]
    assert codes == [201] * 10 + [429] * 2
    refused = hub.report(nonce="z" * 20)
    assert int(refused.headers["retry-after"]) > 0 and refused.json()["code"] == "limit"
    assert hub.report(nonce=f"{3:020}").status_code == 201
    assert hub.report("pk_b", origin="https://kantor.example").status_code == 201
    hub.clock.now += 61
    assert hub.report(nonce="z" * 20).status_code == 201


def test_key_limit_and_daily_cap(hub):
    hub.ctx = Context(Settings(data=hub.settings.data, intake_origin=INTAKE, secret=KEY, client_ip_header="X-Real-IP"), hub.db, hub.clock)
    app = FastAPI()
    app.include_router(api.build(hub.ctx))
    hub.web = TestClient(app, base_url=INTAKE)

    def send(n):
        return hub.post("pk_a/reports", {"token": hub.token(), "nonce": f"{n:020}", "message": "rusak"}, **{"X-Real-IP": f"10.0.0.{n}"})
    assert [send(n).status_code for n in range(31)] == [201] * 30 + [429]
    hub.clock.now += 61
    hub.sql("UPDATE projects SET ticket_cap=31 WHERE id='a'")
    assert send(40).status_code == 201
    full = send(41)
    assert full.status_code == 429 and 0 < int(full.headers["retry-after"]) <= 86401
    assert hub.report("pk_b", origin="https://kantor.example").status_code == 201
    hub.clock.now += int(full.headers["retry-after"])
    assert send(41).status_code == 201


# Signals

def test_signals_are_cleaned_again_and_long_lists_keep_the_newest(hub):
    stack = ("TypeError: x\n    at pay (https://toko.example/assets/app.js?v=9:10:5)\n"
             "    at https://cdn.example/users/budi@contoh.id/orders/99812/x.js:3:1")
    errors = [{"message": f"gagal {n} https://toko.example/pesanan/88123?token=abc", "stack": stack, "at": AT} for n in range(8)]
    requests = [{"method": "POST", "path": f"https://api.example/v1/orders/{n}?key=1", "status": 500, "at": AT} for n in range(15)]
    requests.append({"method": "GET", "path": "/ok", "status": 204, "at": AT})
    hub.sent(signals=signals(page="/users/budi@contoh.id/8812?a=b#c", title="Pesanan budi@contoh.id", errors=errors, requests=requests))
    row = hub.one("SELECT * FROM signals")
    data = json.loads(row["data"])
    assert row["page"] == data["page"] == "/users/:id/:id"
    # Stored with the report, because staff may route it before triage has run.
    assert row["signature"] == "POST /v1/orders/:id 500"
    assert len(data["errors"]) == 5 and data["errors"][0]["message"] == "gagal 3 /pesanan/:id"
    assert "/assets/app.js:10:5" in data["errors"][0]["stack"] and "/users/:id/orders/:id/x.js:3:1" in data["errors"][0]["stack"]
    assert len(data["requests"]) == 9 and data["requests"][0]["path"] == "/v1/orders/:id"
    for leak in ("budi", "token", "abc", "99812", "88123", "toko.example", "cdn.example", "key="):
        assert leak not in row["data"], leak
    assert set(data) == {"page", "title", "browser", "viewport", "locale", "release", "errors", "requests"}


def test_capture_switch_drops_errors_and_requests(hub):
    hub.sql("UPDATE projects SET capture_errors=0")
    hub.sent(signals=signals(errors=[{"message": "x", "at": AT}], requests=[{"method": "GET", "path": "/", "status": 0, "at": AT}]))
    data = json.loads(hub.one("SELECT data FROM signals")["data"])
    assert data["errors"] == data["requests"] == [] and data["page"] == "/bayar"


def test_removed_details_store_no_signals(hub):
    hub.sent(signals=None)
    assert not hub.sql("SELECT * FROM signals")


def test_hostile_signal_text_is_fast(hub):
    began = time.perf_counter()
    for text in ("a://" * 500, "?a=" * 600, "/" * 2000, "a" * 2000, "https://" + "x" * 1900, ":1" * 900, "password=" * 220):
        hub.clock.now += 61
        hub.sent(nonce=digest(text)[:30], signals=signals(errors=[{"message": text[:300], "stack": text[:2000], "at": AT}]))
    assert time.perf_counter() - began < 3


# Installation checks

def test_seen_records_the_script_and_checks_the_code(hub):
    assert hub.post("pk_a/seen", {"token": hub.token(origin="hosted")}).json() == {"check": False}
    assert hub.one("SELECT * FROM installs") is None
    hub.sql("INSERT INTO installs(project_id,check_digest,check_expires) VALUES('a',?,?)", digest("kode-uji"), hub.clock() + 60)
    assert hub.post("pk_a/seen", {"token": hub.token(), "check": "salah"}).json() == {"check": False}
    row = hub.one("SELECT * FROM installs")
    assert row["script_at"] == row["origin_at"] == hub.clock() and row["checked_at"] is None
    assert hub.post("pk_a/seen", {"token": hub.token(), "check": "kode-uji"}).json() == {"check": True}
    assert hub.one("SELECT checked_at FROM installs")["checked_at"] == hub.clock()
    hub.clock.now += 61
    assert hub.post("pk_a/seen", {"token": hub.token(), "check": "kode-uji"}).json() == {"check": False}


def test_test_reports_skip_triage_and_update_the_installation(hub):
    _, ticket = hub.sent(test=True)
    assert ticket["test"] is True and not hub.jobs() and hub.one("SELECT test FROM tickets")["test"] == 1
    assert hub.one("SELECT report_at FROM installs")["report_at"] == hub.clock()
    hub.sql("DELETE FROM installs")
    hub.sent(nonce="h" * 20, origin="hosted")
    assert hub.one("SELECT * FROM installs") is None


# Identity

def test_valid_identity_is_stored_and_a_typed_name_is_dropped(hub):
    hub.sql("UPDATE projects SET identity_secret=?", SECRET)
    hub.sent(identity=jwt(name="Budi S"), name="Direktur")
    row = hub.one("SELECT * FROM tickets")
    assert (row["reporter_sub"], row["reporter_name"]) == ("77", "Budi S")
    assert hub.one("SELECT identity_at FROM installs")["identity_at"] == hub.clock()
    hub.sent(nonce="x" * 20, identity=jwt(), name="Direktur")
    assert hub.one("SELECT reporter_name FROM tickets WHERE nonce=?", "x" * 20)["reporter_name"] is None


@pytest.mark.parametrize("bad", ["x", "a.b.c", jwt(secret="lain" * 10), jwt(aud="pk_b"), jwt(exp=Clock.now - 61, iat=Clock.now - 200),
                                 jwt(exp=Clock.now + 9000), jwt(sub=""), jwt(head={"alg": "none"})])
def test_bad_identity_stores_an_unverified_report(hub, bad):
    hub.sql("UPDATE projects SET identity_secret=?", SECRET)
    hub.sent(identity=bad, name="Budi")
    row = hub.one("SELECT * FROM tickets")
    assert (row["reporter_sub"], row["reporter_name"]) == (None, "Budi")
    assert hub.post("pk_a/mine", {"token": hub.token(), "identity": bad}).status_code == 401


def test_a_token_too_deep_to_parse_is_a_bad_identity(hub, monkeypatch):
    """Python gives up on deep JSON at a depth that differs between systems."""
    from tara.core import web
    hub.sql("UPDATE projects SET identity_secret=?", SECRET)
    token, real, deep = hub.token(), json.loads, base64.urlsafe_b64encode(b"[" * 3000).decode() + ".e30.AA"

    def loads(text, *args, **kwargs):
        if bytes(text[:9] if isinstance(text, bytes) else b"") == b"[" * 9:
            raise RecursionError()
        return real(text, *args, **kwargs)
    monkeypatch.setattr(web, "json", SimpleNamespace(loads=loads, dumps=json.dumps))
    hub.sent(identity=deep, name="Budi")
    assert hub.one("SELECT reporter_sub,reporter_name FROM tickets") == {"reporter_sub": None, "reporter_name": "Budi"}
    assert hub.post("pk_a/mine", {"token": token, "identity": deep}).status_code == 401


def test_identity_without_a_secret_is_never_trusted(hub):
    known = lambda: boot(hub.web.get("/frame/pk_a", headers={"Referer": SHOP + "/"}))["identity"]
    assert known() is False
    hub.sql("UPDATE projects SET identity_secret=? WHERE site_key='pk_a'", SECRET)
    assert known() is True
    hub.sql("UPDATE projects SET identity_secret=NULL")
    hub.sent(identity=jwt())
    assert hub.one("SELECT reporter_sub FROM tickets")["reporter_sub"] is None
    assert hub.post("pk_a/mine", {"token": hub.token(), "identity": jwt()}).status_code == 401


def test_mine_lists_only_that_person_in_that_project(hub):
    hub.sql("UPDATE projects SET identity_secret=?", SECRET)
    receipt, ticket = hub.sent(identity=jwt())
    hub.sent(nonce="1" * 20, identity=jwt(sub="78"))
    hub.sent(nonce="2" * 20)
    hub.sent(key="pk_b", origin="https://kantor.example", identity=jwt(aud="pk_b"))
    found = hub.post("pk_a/mine", {"token": hub.token(), "identity": jwt()}).json()
    assert [(t["id"], t["receipt"]) for t in found] == [(ticket["id"], receipt)]


# Receipts

def test_receipt_opens_one_report_without_staff_evidence(hub):
    receipt, ticket = hub.sent(signals=signals(errors=[{"message": "TypeError rahasia-kode", "stack": "at src/checkout.js:1", "at": AT}]))
    hub.sql("INSERT INTO problems(id,org_id,project_id,title,created,updated) VALUES('PB-1','o','a','judul internal',1,1)")
    hub.sql("UPDATE tickets SET title='judul internal',reason='alasan internal',problem_id='PB-1',contact='wa',similar_id='PB-1'")
    with hub.db.write() as db:
        flow.event(db, 1, "o", "note", "catatan internal", ticket=ticket["id"], author="team")
        flow.event(db, 2, "o", "reply", "Coba muat ulang ya", ticket=ticket["id"], author="team", actor="Rina", public=True)
        flow.event(db, 3, "o", "released", "Dirilis", ticket=ticket["id"], public=True)
    answer = hub.post("receipts/read", {"receipt": receipt})
    assert [r["body"] for r in answer.json()["replies"]] == ["Coba muat ulang ya"]
    for leak in ("internal", "checkout.js", "rahasia-kode", "PB-1"):
        assert leak not in answer.text


def test_wrong_receipts_are_limited_and_valid_ones_still_open(hub):
    receipt, _ = hub.sent()
    codes = [hub.post("receipts/read", {"receipt": "x" * 43}).status_code for _ in range(21)]
    assert codes == [404] * 20 + [429]
    assert hub.post("receipts/reply", {"receipt": "' OR 1=1 --", "body": "x"}).status_code == 429
    assert hub.post("receipts/read", {"receipt": receipt}).status_code == 200
    assert hub.post("receipts/read", {"receipt": digest(receipt)[:43]}).status_code == 429


def test_receipts_survive_a_disabled_key(hub):
    receipt, _ = hub.sent()
    hub.sql("UPDATE projects SET key_active=0")
    assert hub.post("receipts/read", {"receipt": receipt}).status_code == 200


@pytest.mark.parametrize("status,extra,text", [
    ("it", {}, "Laporanmu menunggu diperiksa oleh Rina."), ("explained", {"kind": "note", "answer": "Muat ulang."}, "Muat ulang."),
    ("explained", {"kind": "note", "note": "n"}, "Isi catatan"), ("closed", {"kind": "staff", "answer": "Sudah lama."}, "Sudah lama."),
    ("closed", {}, flow.ANSWERS["closed"]), ("code", {"kind": "code", "answer": "teks model"}, "Penanggung jawabnya Rina."),
    ("it", {"kind": "aneh", "answer": "teks model"}, "Laporanmu menunggu diperiksa oleh Rina.")])
def test_answers_come_from_templates_notes_or_staff(hub, status, extra, text):
    receipt, ticket = hub.sent()
    hub.sql("INSERT INTO notes VALUES('n','a','Judul','Isi catatan',1)")
    hub.status(ticket["id"], status, **extra)
    answer = hub.post("receipts/read", {"receipt": receipt}).json()["answer"]
    assert text in answer and "teks model" not in answer


def test_contact_name_with_braces_stays_text(hub):
    hub.sql("UPDATE users SET name='{contact} {0.__class__}'")
    receipt, ticket = hub.sent()
    hub.status(ticket["id"], "it")
    assert "{0.__class__}" in hub.post("receipts/read", {"receipt": receipt}).json()["answer"]


def ask(hub, key):
    receipt, ticket = hub.sent()
    hub.sql("UPDATE jobs SET state='done'")
    hub.sql("UPDATE tickets SET question=?", key)
    hub.status(ticket["id"], "question")
    return receipt, ticket["id"]


def test_follow_up_answer_restarts_triage_once(hub):
    receipt, ticket = ask(hub, "what_happened")
    view = hub.post("receipts/read", {"receipt": receipt}).json()
    assert [o["label"] for o in view["question"]["options"]] == ["Tidak terjadi apa-apa", "Muncul pesan error", "Datanya salah"]
    assert hub.post("receipts/answer", {"receipt": receipt, "answer": "lainnya"}).status_code == 422
    done = hub.post("receipts/answer", {"receipt": receipt, "answer": "error"}).json()
    assert done["question"] is None and done["status"] == "received" and done["replies"][-1]["body"] == "Muncul pesan error"
    row = hub.one("SELECT asked,question_answer FROM tickets")
    assert row == {"asked": 1, "question_answer": "Muncul pesan error"}
    job = hub.jobs()[-1]
    assert job["state"] == "queued" and json.loads(job["input"]) == {"asked": 1} and len(hub.jobs()) == 2
    again = hub.post("receipts/answer", {"receipt": receipt, "answer": "error"})
    assert again.status_code == 409 and again.json()["code"] == "state" and len(hub.jobs()) == 2


def test_free_text_answer_is_masked_and_bounded_and_a_skip_moves_on(hub):
    receipt, _ = ask(hub, "where")
    assert hub.post("receipts/answer", {"receipt": receipt, "answer": "x" * 121}).status_code == 422
    assert hub.post("receipts/answer", {"receipt": receipt, "answer": "halaman akun budi@contoh.id"}).status_code == 200
    assert hub.one("SELECT question_answer FROM tickets")["question_answer"] == "halaman akun [email disamarkan]"


def test_skipped_question(hub):
    receipt, _ = ask(hub, "when")
    done = hub.post("receipts/answer", {"receipt": receipt, "answer": ""}).json()
    assert done["question"] is None and done["replies"] == [] and hub.jobs()[-1]["state"] == "queued"
    assert hub.one("SELECT asked,question_answer FROM tickets") == {"asked": 1, "question_answer": ""}


def released(hub):
    receipt, ticket = hub.sent()
    with hub.db.write() as db:
        row = db.execute("SELECT * FROM tickets").fetchone()
        problem = flow.to_problem(db, hub.clock(), row, title="Bayar gagal")
        flow.release(db, hub.clock(), db.execute("SELECT * FROM problems").fetchone(), "Dewi")
    return receipt, ticket["id"], problem


def test_confirmation_verifies_and_can_be_taken_back(hub):
    receipt, _, _ = released(hub)
    assert hub.post("receipts/read", {"receipt": receipt}).json()["can_confirm"] is True
    done = hub.post("receipts/confirm", {"receipt": receipt, "works": True}).json()
    assert done["status"] == "verified" and done["can_confirm"] is False and done["replies"] == []
    assert hub.one("SELECT status FROM problems")["status"] == "verified"
    assert hub.post("receipts/confirm", {"receipt": receipt, "works": True}).status_code == 409
    back = hub.post("receipts/confirm", {"receipt": receipt, "works": False, "detail": "Kambuh, hubungi budi@contoh.id"}).json()
    assert back["status"] == "code" and back["replies"][-1]["body"] == "Kambuh, hubungi [email disamarkan]"
    assert hub.one("SELECT status,regressions FROM problems") == {"status": "open", "regressions": 1}


def test_a_long_explanation_is_told_its_limit(hub):
    receipt, _, _ = released(hub)
    answer = hub.post("receipts/confirm", {"receipt": receipt, "works": False, "detail": "x" * 2100})
    assert answer.status_code == 422 and answer.json()["detail"] == "Tulis keterangannya paling banyak 1.000 karakter."


def test_confirmation_needs_a_release(hub):
    receipt, _ = hub.sent()
    for works in (True, False):
        assert hub.post("receipts/confirm", {"receipt": receipt, "works": works}).status_code == 409
    assert hub.post("receipts/confirm", {"receipt": receipt, "works": "yes"}).status_code == 422
    assert hub.one("SELECT status FROM tickets")["status"] == "received"


def test_replies_are_masked_stored_and_limited(hub):
    receipt, ticket = hub.sent()
    hub.clock.now += 5
    done = hub.post("receipts/reply", {"receipt": receipt, "body": "Kata sandi: contoh123, tetap gagal"}).json()
    assert done["replies"] == [{"from": "you", "body": "Kata sandi: [rahasia disamarkan], tetap gagal", "at": flow.iso(hub.clock())}]
    assert hub.one("SELECT updated,status FROM tickets") == {"updated": hub.clock(), "status": "received"}
    codes = [hub.post("receipts/reply", {"receipt": receipt, "body": "lagi"}).status_code for _ in range(30)]
    assert codes == [200] * 29 + [429]
    assert hub.post("receipts/reply", {"receipt": receipt, "body": " "}).status_code == 422


@pytest.mark.parametrize("status", ["explained", "closed"])
def test_a_reply_to_an_answer_brings_the_report_back(hub, status):
    receipt, ticket = hub.sent()
    hub.status(ticket["id"], status, kind="staff", answer="Coba muat ulang.")
    done = hub.post("receipts/reply", {"receipt": receipt, "body": "Masih tidak bisa"}).json()
    assert (done["status"], done["answer"], done["replies"][-1]["body"]) == ("it", "Coba muat ulang.", "Masih tidak bisa")
    assert hub.sql("SELECT kind,public FROM events ORDER BY id DESC LIMIT 1") == [{"kind": "returned", "public": 0}]


def test_a_reply_after_a_release_keeps_the_question_open(hub):
    receipt, _, _ = released(hub)
    done = hub.post("receipts/reply", {"receipt": receipt, "body": "Tombolnya di mana?"}).json()
    assert done["status"] == "released" and done["can_confirm"] is True


def test_the_waiting_sentence_ends_when_staff_have_replied(hub):
    receipt, ticket = hub.sent()
    hub.status(ticket["id"], "it")
    waiting = "Laporanmu menunggu diperiksa oleh Rina."
    assert hub.post("receipts/read", {"receipt": receipt}).json()["answer"] == waiting
    with hub.db.write() as db:
        flow.event(db, 1, "o", "reply", "Coba perbesar layarnya", ticket=ticket["id"], author="team", public=True)
    assert hub.post("receipts/read", {"receipt": receipt}).json()["answer"] == "Petugas sudah membalas. Lihat percakapan di bawah."
    assert hub.post("receipts/reply", {"receipt": receipt, "body": "Belum bisa"}).json()["answer"] == waiting


def test_receipt_depends_on_key_project_and_nonce():
    made = {receipt_for(k, p, n) for k in (b"a", b"b") for p in ("1", "2") for n in ("x", "y")}
    assert len(made) == 8 and all(re.fullmatch(r"[\w-]{43}", r) for r in made)


def test_intake_never_selects_staff_tables():
    source = "\n".join(p.read_text(encoding="utf-8") for p in Path(api.__file__).parent.glob("*.py"))
    code = "\n".join(line for line in source.splitlines() if not line.strip().startswith("#"))
    assert not re.search(r"(?i)\b(?:from|join)\s+(?:signals|jobs|proposals|calls|audit|sessions)\b", code.replace("from .signals", ""))
    assert "cookie" not in code.lower().replace("no cookies", "").replace("reads a cookie", "")
