"""Application-incident boundaries, root cause fixes, governance and persistence."""
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import httpx
import pytest

from backend.gateway import ModelError
from scripts.check_regression import feed, verify, version
from scripts.check_tara import Browser
from shop.jira import Jira
from shop.main import create_app
from tara import ops
from tara.contracts import Denied
from tara.policy import Advice, Probe
from tara.scope import ScopeError, check
from workapps import forms, reports
from workapps.storage import connect


def build(path, *, writes=True, gateway=None, **kw):
    return create_app(path, env={"WRITE_ENABLED": str(writes).lower()}, background=False, gateway=gateway, **kw)


@pytest.fixture()
def app(tmp_path):
    return build(tmp_path)


@pytest.fixture()
def client(app):
    user = Browser(app)
    yield user
    user.close()


def request_export(user, text="Laporan gagal diunduh"):
    return user.report("reports", text).json()["id"]


def pending_form(user):
    ref = user.form()
    return user.report("forms", "Habis klik kirim kok muncul error?", ref).json()["id"]


def pair(app, a):
    b = Browser(app)
    code = a.call("POST", "invites", {}).json()["code"]
    b.csrf = b.call("POST", "join", {"code": code}).json()["csrf"]
    return b


def completed(user, key):
    assert user.app.state.tara.process_one()
    return user.result(key)


def change_count(engine):
    with connect(engine.projects["reports"].path) as db:
        return db.execute("SELECT count(*) FROM reports WHERE operation IS NOT NULL").fetchone()[0]


@pytest.mark.parametrize("text", ["Ongkirnya berapa?", "Apakah produknya ada?", "Tolong minta akses",
                                   "Kenapa paket saya telat?", "Kenapa omzet turun?", "Tolong analisis target penjualan",
                                   "Where is my package?", "How to export CSV?", "Minta akses ke aplikasi",
                                   "KPI kok turun terus", "Angkanya beda", "Totalnya beda", "Bingung nih",
                                   "tidak ada error kok", "Kok pesanan saya belum sampai?"])
def test_no_incident(text):
    with pytest.raises(ScopeError):
        check(text, connected=True)


@pytest.mark.parametrize("text", ["Tombolnya ngilang pas dikecilin", "Website kami tiba-tiba blank",
                                   "Dasbor kok masih kemarin?", "Halaman checkout loading terus",
                                   "Harga jadi salah setelah sistem error", "Fitur yang baru tidak jalan",
                                   "Dari tadi aplikasi nggak bisa kebuka", "Unduh laporan gagal",
                                   "Dashboard belum diperbarui", "Angkanya beda karena filter rusak",
                                   "Nothing works, page is blank", "My website is down"])
def test_still_accept_unknown_technical_incidents(text):
    check(text)


def test_business_and_clarification_do_not_probe_apps(client, monkeypatch):
    engine = client.app.state.tara
    def should_not_run(*args):
        pytest.fail("incident scope must be checked first")
    monkeypatch.setattr(engine.projects["reports"], "context", should_not_run)
    assert client.report("reports", "Angkanya beda", status=422).json()["clarification"]
    assert not client.report("reports", "Kenapa penjualan turun?", status=422).json()["clarification"]
    assert client.call("GET", "tickets").json() == []
    assert not engine.process_one()


def test_invalid_or_private_data_not_retained(client):
    for text in ("gagal kirim, email test@example.com", "login error https://private.invalid",
                 "gagal kirim, OTP 799131", "gagal unduh 08123456789", "file gagal \u0003"):
        client.report("reports", text, status=422)
    client.report("other", "Laman gagal", "FM-AABBCCDDEE", status=422)
    client.report("fake", "Laman gagal", status=404)
    client.call("POST", "projects/forms", {"topic": "example"}, status=422)
    client.call("POST", "tickets", dict(project="forms", message="gagal kirim", role="operator",
                                       request_id=str(uuid4())), status=422)
    assert not client.call("GET", "tickets").json()


def test_no_authority_from_reporter(client):
    client.call("POST", "projects/forms", {"topic": ""}, headers={"x-csrf-token": ""}, status=403)
    client.call("POST", "invites", {}, headers={"X-CSRF-Token": ""}, status=403)
    client.call("POST", "invites", {}, headers={"Origin": "https://different"}, status=403)
    client.call("POST", "invites", {}, headers={"Sec-Fetch-Site": "cross-site"}, status=403)
    key = pending_form(client)
    assert completed(client, key)["status"] == "developer"
    for path in (f"tickets/{key}/close", "release-forms"):
        assert client.call("POST", path, {"note": "sudah benar dan beres"}, status=None).status_code in {404, 405}
    assert client.result(key)["status"] == "developer"


def test_one_use_invite_conflict_and_isolation(app, client):
    guest, outsider = Browser(app), Browser(app)
    code = client.call("POST", "invites", {}).json()
    assert code["expires_in"] == 900
    item = {"code": code["code"]}
    outsider.report("other", "Halaman tampil putih")
    outsider.call("POST", "join", item, status=409)
    old_csrf = guest.csrf
    guest.csrf = guest.call("POST", "join", item).json()["csrf"]
    guest.call("POST", "invites", {}, headers={"X-CSRF-Token": old_csrf}, status=403)
    Browser(app).call("POST", "join", item, status=404)
    ref = client.form()
    guest.report("forms", "Kirim gagal", ref, status=404)
    assert guest.call("GET", "projects/forms").json()["reference"] is None
    key = client.report("forms", "Kirim gagal", ref).json()["id"]
    guest.call("GET", "tickets/"+key, status=404)
    assert not guest.call("GET", "tickets").json()


def test_invite_and_session_expiry(tmp_path):
    now = [100000]
    app = build(tmp_path, clock=lambda: now[0])
    first, second = Browser(app), Browser(app)
    code = first.call("POST", "invites", {}).json()["code"]
    now[0] += 901
    second.call("POST", "join", {"code": code}, status=404)
    now[0] += 14*86400
    first.call("GET", "tickets", status=401)


def test_join_preserves_existing_form_and_report(app, client):
    for path, body, status in (("projects/forms", {"topic": "Panduan merek"}, 500),
                               ("projects/reports/generate", {}, 200)):
        guest = Browser(app)
        guest.call("POST", path, body, status=status)
        code = client.call("POST", "invites", {}).json()["code"]
        guest.call("POST", "join", {"code": code}, status=409)


def test_empty_field_explained_without_incident_problem(client):
    key = client.report("forms", "Kok ga bisa kirim?", client.form("", 422)).json()["id"]
    answer = completed(client, key)
    assert answer["status"] == "explained" and not answer["verified"]
    assert answer["outcome"] == "expected" and answer["problem_id"] is None
    engine = client.app.state.tara
    with connect(engine.projects["forms"].path) as db:
        assert not db.execute("SELECT 1 FROM submissions").fetchone()
    assert not ops.queue(engine)


def test_no_guess_after_several_attempts(client):
    client.form("", 422)
    saved = client.form()
    case = client.report("forms", "Kirim gagal").json()
    assert completed(client, case["id"])["status"] == "it"
    case = client.report("forms", "Kirim gagal", saved).json()
    assert completed(client, case["id"])["status"] == "developer"


def test_no_replay_single_submission_per_person_and_root_fix(app, client):
    guest, other = pair(app, client), Browser(app)
    engine = app.state.tara
    key_a, key_b = pending_form(client), pending_form(guest)
    a, b = completed(client, key_a), completed(guest, key_b)
    assert a["problem_id"] == b["problem_id"] and a["status"] == b["status"] == "developer"
    assert [s["kind"] for s in a["steps"]] == ["context", "log", "query", "code", "decision", "handoff"]
    snippet = a["steps"][3]
    assert 'result["ticket_id"]' in snippet["snippet"].splitlines()[snippet["highlight"]-snippet["line"]]
    assert "WHERE workspace = ? AND request_id = ?" in a["steps"][2]["snippet"]
    assert not a["verified"] and not b["verified"] and len(ops.queue(engine)) == 2
    client.form()
    assert client.call("GET", "projects/forms").json()["error"] == forms.ERROR
    problem = a["problem_id"]
    with pytest.raises(Denied):
        ops.release_confirmation(engine, problem, "untested", "CHG-15")
    with pytest.raises(Denied):
        ops.release_confirmation(engine, problem, forms.FIXED, "")
    assert ops.release_confirmation(engine, problem, forms.FIXED, "CHG-15")["changed"] == 2
    assert ops.release_confirmation(engine, problem, forms.FIXED, "CHG-15")["changed"] == 0
    with connect(engine.projects["forms"].path) as db:
        assert db.execute("SELECT count(*) FROM submissions").fetchone()[0] == 2
    for actor, number in [(client,key_a), (guest,key_b)]:
        resolved = actor.result(number)
        assert resolved["verified"] and resolved["status"] == "closed" and resolved["team"] == "Tim Aplikasi"
        assert resolved["steps"][-2]["kind"] == "human"
        page = actor.call("GET", "projects/forms").json()
        assert page["error"] is None and page["reference"] in page["confirmation"]
        actor.form("Templat dokumen", 200)
        actor.form("", 422)
    other.form()
    assert not ops.queue(engine)


def test_no_close_if_developer_regression_fails(client, monkeypatch):
    ticket = completed(client, pending_form(client))
    monkeypatch.setattr(forms, "candidate_passes", lambda: False)
    with pytest.raises(Denied):
        ops.release_confirmation(client.app.state.tara, ticket["problem_id"], forms.FIXED, "CHG-16")
    assert client.result(ticket["id"])["status"] == "developer"
    assert client.call("GET", "projects/forms").json()["release"] == forms.OLD


def test_csv_regression_control_and_future_inputs(client):
    assert not reports.regressions(reports.OLD)
    assert reports.regressions(reports.FIXED)
    assert not reports.matches(b"\xff", reports.records(1))
    client.call("GET", "projects/reports/file", status=409)
    assert client.call("POST", "projects/reports/generate", {}).json()["status"] == "failed"
    case = completed(client, request_export(client))
    assert case["status"] == "resolved" and case["verified"] and case["outcome"] == "code_fix"
    for period in range(2,13):
        payload = client.call("GET", "projects/reports/file").content
        assert reports.parse(payload) == [reports.HEADER, *reports.records(period)]
        assert client.call("POST", "projects/reports/generate", {}).json()["status"] == "ready"
    assert completed(client, request_export(client))["status"] == "it"
    assert change_count(client.app.state.tara) == 1


def test_shared_release_survives_reboot_no_rewrite(tmp_path, app, client):
    b = pair(app, client)
    other = Browser(app)
    a_id, b_id = request_export(client), request_export(b)
    a, second = completed(client, a_id), completed(b, b_id)
    assert a["problem_id"] == second["problem_id"] and a["status"] == second["status"] == "resolved"
    assert not any(step["kind"] == "action" for step in second["steps"])
    assert other.call("GET", "projects/reports").json()["release"] == reports.OLD
    b.call("GET", "tickets/"+a_id, status=404)
    again = build(tmp_path)
    fresh = Browser(again)
    fresh.client.cookies.clear()
    fresh.client.cookies.update(b.client.cookies)
    fresh.csrf = b.csrf
    assert fresh.call("POST", "projects/reports/generate", {}).json()["release"] == reports.FIXED
    assert fresh.result(b_id)["verified"]
    assert change_count(again.state.tara) == 1


def test_concurrent_tickets_cannot_apply_twice(client, monkeypatch):
    engine = client.app.state.tara
    adapter = engine.projects["reports"]
    original, apply = adapter.diagnose, adapter.apply
    barrier, writes = Barrier(2), []
    def after_read(*args):
        finding = original(*args)
        barrier.wait(timeout=8)
        return finding
    def count(*args):
        writes.append(args[-1])
        return apply(*args)
    monkeypatch.setattr(adapter, "diagnose", after_read)
    monkeypatch.setattr(adapter, "apply", count)
    ids = [request_export(client) for _ in range(2)]
    with ThreadPoolExecutor(2) as pool:
        assert all(pool.map(lambda _: engine.process_one(), range(2)))
    cases = [client.result(k) for k in ids]
    assert len(writes) == 1 and len({c["problem_id"] for c in cases}) == 1
    assert all(c["verified"] and c["status"] == "resolved" for c in cases)
    assert sum(step["kind"] == "action" for c in cases for step in c["steps"]) == 1


def test_duplicate_message_and_changed_payload(client):
    nonce = str(uuid4())
    first = client.report("reports", "Ekspor gagal", nonce=nonce).json()
    assert client.report("reports", "Ekspor gagal", nonce=nonce).json()["id"] == first["id"]
    client.report("reports", "Ekspor error lagi", nonce=nonce, status=422)
    assert len(client.call("GET", "tickets").json()) == 1


@pytest.mark.parametrize("grant", sorted(reports.READS | reports.CHANGE))
def test_each_grant_required(client, grant):
    engine = client.app.state.tara
    proj = engine.projects["reports"]
    proj.profile = replace(proj.profile, permissions=proj.profile.permissions-{grant})
    case = completed(client, request_export(client))
    assert case["status"] in {"it","developer"} and not case["verified"]
    assert not change_count(engine)


@pytest.mark.parametrize("grant", sorted(forms.PROFILE.permissions))
def test_each_form_grant_required(client, grant):
    engine = client.app.state.tara
    proj = engine.projects["forms"]
    proj.profile = replace(proj.profile, permissions=proj.profile.permissions-{grant})
    case = completed(client, pending_form(client))
    assert case["status"] == "it" and not any(s["kind"] == "code" for s in case["steps"])


def test_no_writes_when_disabled(tmp_path):
    engine_app = build(tmp_path, writes=False)
    user = Browser(engine_app)
    ticket = completed(user, request_export(user))
    assert ticket["status"] == "developer" and not ticket["verified"] and not change_count(engine_app.state.tara)


class Stub:
    def __init__(self, on_advice=lambda: None):
        self.requests = []
        self.callback = on_advice

    def complete(self, system, payload, model, batch):
        self.requests.append(payload)
        if model is Probe:
            return Probe(next_step="INSPECT")
        self.callback()
        return Advice(assessment="REVIEWED_FIX", action="APPLY_REVIEWED_FIX")


@pytest.mark.parametrize("event", ["write_stop", "revoke", "replace", "model_error", "new_version"])
def test_changes_during_model_call_block_execution(app, tmp_path, client, event):
    engine = app.state.tara
    proj = engine.projects["reports"]
    def interrupt():
        if event == "write_stop":
            (tmp_path/"STOP_WRITES").touch()
        elif event == "revoke":
            proj.profile = replace(proj.profile, permissions=frozenset())
        elif event == "replace":
            engine.projects["reports"] = reports.Reports(proj.path)
        elif event == "new_version":
            proj.profile = replace(proj.profile, release="new")
        else:
            raise ModelError("BUDGET_EXHAUSTED")
    engine.gateway = Stub(interrupt)
    case = completed(client, request_export(client))
    assert case["status"] == "it" and not case["verified"] and not change_count(engine)


def test_model_cannot_approve_form_or_read_private_values(client):
    engine = client.app.state.tara
    engine.gateway = Stub()
    ref = client.form()
    key = client.report("forms", "Tolong, saya JojoX. Kok gagal kirim?", ref).json()["id"]
    case = completed(client, key)
    assert case["status"] == "it"
    captured = json.dumps(engine.gateway.requests).lower()
    assert len(engine.gateway.requests) == 2
    for term in (ref.lower(), "jojox", key.lower(), "select state", "workapps/", "panduan merek"):
        assert term not in captured
    assert client.call("GET", "projects/forms").json()["release"] == forms.OLD


def test_failed_file_verification_never_closes(client, monkeypatch):
    engine = client.app.state.tara
    monkeypatch.setattr(engine.projects["reports"], "file", lambda _: b"OK")
    case = completed(client, request_export(client))
    assert not case["verified"] and case["status"] == "it"
    assert change_count(engine) == 1
    assert completed(client, request_export(client))["status"] == "it"


def test_restart_after_side_effect_only_rechecks(tmp_path, monkeypatch):
    now = [20000]
    app = build(tmp_path, clock=lambda: now[0])
    user, engine = Browser(app), app.state.tara
    key = request_export(user)
    def crash(*_):
        raise SystemExit()
    monkeypatch.setattr(engine, "verify", crash)
    with pytest.raises(SystemExit):
        engine.process_one()
    assert user.result(key)["status"] == "verifying"
    now[0] += 66
    recovered = build(tmp_path, clock=lambda: now[0]).state.tara
    monkeypatch.setattr(recovered.projects["reports"], "apply", lambda *_: pytest.fail("duplicate write"))
    assert recovered.process_one() and user.result(key)["verified"] and change_count(recovered) == 1


def test_form_jira_private_only_and_no_text_leak(client, tmp_path):
    ticket = completed(client, pending_form(client))
    engine = client.app.state.tara
    site = "https://test.atlassian.net"
    env = {"JIRA_BASE_URL": site, "JIRA_PROJECT_KEY": "QA", "JIRA_EMAIL": "test@example.org",
           "JIRA_API_TOKEN": "fake-test-only"}
    jira = Jira.from_env(env, tmp_path/"mock-jira.db", transport=httpx.MockTransport(lambda r: pytest.fail("external")))
    with pytest.raises(Denied):
        ops.publish_jira(engine, jira, ticket["problem_id"], site, "OTHER")
    for _ in range(2):
        assert ops.publish_jira(engine, jira, ticket["problem_id"], site, "QA")["state"] == "pending"
    with connect(jira.db) as db:
        items = db.execute("SELECT payload FROM jira_outbox").fetchall()
        assert len(items) == 1 and ticket["message"] not in items[0][0] and "FM-" not in items[0][0]
    assert client.result(ticket["id"])["status"] == "developer"


@pytest.mark.parametrize(("name","detail"), [
    ("Kelas, Pagi", "Koma"), ('"Kelas"', "petik"), ("Kelas\nTimur", "baris"),
    ("Kelas\rTimur", "baris"), ("Kelas\r\nTimur", "baris"), ('"Kelas,\nTimur"', "Koma"),
])
def test_csv_diagnosis_uses_the_failing_input_without_leaking_it(client, name, detail):
    engine = client.app.state.tara
    adapter = engine.projects["reports"]
    with connect(engine.path) as db:
        org = db.execute("SELECT org FROM spaces").fetchone()[0]
    source = [["Utuh", "15", "3"], [name, "18", "7"]]
    feed(adapter, org, 9, source)
    prior = version(adapter, org)
    case = completed(client, request_export(client))
    assert case["verified"] and case["outcome"] == "code_fix"
    location = next(step for step in case["steps"] if step["kind"] == "code")
    assert detail in location["title"] and "Kelas" not in json.dumps(case)
    assert version(adapter, org)["data"] == prior["data"]
    verify(client.call("GET", "projects/reports/file").content, source)


@pytest.mark.parametrize(("rows", "expected"), [
    ([["A", "2", "1"]], "ready"), ([['A"Z', "5", "3"]], "ready"),
    ([["B,C", "2", "1", "0"]], "failed"), ([["A,B", "bukan angka", "5"]], "failed"),
    ([["A,B", "1"]], "failed"), ([], "failed"),
])
def test_no_change_for_valid_exports_or_invalid_source_schema(client, rows, expected):
    engine = client.app.state.tara
    with connect(engine.path) as db:
        org = db.execute("SELECT org FROM spaces").fetchone()[0]
    adapter = engine.projects["reports"]
    feed(adapter, org, 3, rows)
    prior = version(adapter, org)
    assert client.call("GET", "projects/reports").json()["status"] == expected
    case = completed(client, request_export(client))
    assert case["status"] == "it" and not case["verified"]
    assert version(adapter, org) == prior and case["problem_id"] is None


def test_recheck_the_input_after_model_advice_before_reserving_a_fix(client):
    engine = client.app.state.tara
    engine.gateway = Stub(lambda: client.call("POST", "projects/reports/generate", {}))
    first = completed(client, request_export(client))
    assert first["status"] == "it" and not first["verified"] and not first["problem_id"]
    assert change_count(engine) == 0
    engine.gateway = None
    assert completed(client, request_export(client))["verified"] and change_count(engine) == 1


def test_operator_sees_evidence_without_authorizing_changes(client):
    engine = client.app.state.tara
    it = completed(client, client.report("other", "Portal gudang tiba-tiba blank").json()["id"])
    assert ops.show(engine, it["id"]) == it and it["status"] == "it"
    with pytest.raises(LookupError):
        ops.show(engine, "TA-000")
    with pytest.raises(LookupError):
        ops.problem_details(engine, it["id"])
    key = pending_form(client)
    ticket = completed(client, key)
    review = ops.show(engine, ticket["problem_id"])["review"]
    assert review["candidate"] == forms.FIXED and review["tests_passed"]
    assert any(s.startswith('-') and '["ticket_id"]' in s for s in review["diff"])
    assert any(s.startswith('+') and '["request_id"]' in s for s in review["diff"])
    assert client.result(key) == ticket and "review" not in ticket
    assert client.call("GET","projects/forms").json()["release"] == forms.OLD


def test_disabled_writes_still_give_the_developer_a_csv_comparison(tmp_path):
    app = build(tmp_path, writes=False)
    user = Browser(app)
    item = completed(user, request_export(user))
    review = ops.show(app.state.tara, item["problem_id"])["review"]
    assert review["candidate"] == reports.FIXED and review["tests_passed"]
    assert any("writer.writerows" in line for line in review["diff"])
    assert change_count(app.state.tara) == 0 and item["status"] == "developer"
    user.close()


@pytest.mark.parametrize("name", ['"Wakatobi"', "Flores\nTimur", "Trà Vinh, Đồng Tháp", "Petik \"A\",\nBali"])
def test_report_custom_input_and_later_periods(app, client, name):
    peer = pair(app, client)
    other = Browser(app)
    gateway = Stub()
    app.state.tara.gateway = gateway
    url = "projects/reports"
    initial = {"name": name, "visits": 71, "signups": 4}
    result = client.call("POST", url+"/generate", {"period": 1, "campaign": initial}).json()
    assert result["source"] == [[name, "71", "4"]] and result["status"] == "failed"
    assert peer.call("GET", url).json() == result
    assert other.call("GET", url).json()["period"] == 1
    ticket = completed(peer, request_export(peer))
    assert ticket["verified"] and ticket["outcome"] == "code_fix"
    assert name not in json.dumps([ticket, gateway.requests], ensure_ascii=False)
    verify(client.call("GET", url+"/file?period=2").content, [[name, "71", "4"]])
    later = {"name": "Langit, \"biru\"\nPagi", "signups": 13, "visits": 101}
    next_file = peer.call("POST", url+"/generate", {"period": 2, "campaign": later}).json()
    assert next_file["status"] == "ready" and next_file["period"] == 3
    client.call("GET", url+"/file?period=2", status=409)
    client.call("POST", url+"/generate", {"period": 2}, status=409)
    verify(client.call("GET", url+"/file?period=3").content, [[later["name"], "101", "13"]])
    assert client.call("GET", url).json() == next_file and change_count(app.state.tara) == 1
    other.close()


@pytest.mark.parametrize("entry", [
    {"name": "=A1"}, {"name": "＋B2"}, {"name": "-Nilai"}, {"name": "Ini\tdata"}, {"name": "PIN 911"},
    {"name": "nama@example.org"}, {"name": "A\nB\nC\nD"}, {"name": "Apa\u202e"},
    {"signups": 13}, {"visits": -3}, {"visits": True}, {"status": "ready"}, {"writer": "csv-2.2"},
])
def test_reject_invalid_campaign_without_changing_period(client, entry):
    data = {"name": "Utara", "visits": 12, "signups": 4, **entry}
    path = "projects/reports"
    before = client.call("GET", path).json()
    client.call("POST", path+"/generate", {"campaign": data, "period": 1}, status=422)
    assert client.call("GET", path).json() == before


def test_custom_report_control_is_available_on_old_release(client):
    data = {"name": "Semarang", "visits": 10, "signups": 0}
    path = "projects/reports"
    result = client.call("POST", path+"/generate", {"period": 1, "campaign": data}).json()
    assert result["status"] == "ready" and result["release"] == reports.OLD
    verify(client.call("GET", path+"/file?period=2").content, [["Semarang", "10", "0"]])
    assert completed(client, request_export(client))["status"] == "it"
    assert change_count(client.app.state.tara) == 0


