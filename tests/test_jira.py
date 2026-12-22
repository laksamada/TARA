import base64
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import httpx
import pytest

from shop.jira import Jira, label, safe_line


SITE = "https://sela-test.atlassian.net"
CLOUD = "c2e11852-3238-4fe0-94d8-5056da08c334"
ENV = {"JIRA_BASE_URL": SITE, "JIRA_PROJECT_KEY": "SEL", "JIRA_EMAIL": "tara@example.org",
       "JIRA_API_TOKEN": "fake-test-only-token"}
ID = "14a07457f048440c9af69eccc76515f3"
OTHER = "bcc37b1ece4c4364a4a7fdecb075fc80"
SUMMARY = "Sela | Status pengiriman keliru di detail pesanan"
LEGACY_STEPS = [
    "Buat pesanan dengan pengiriman reguler.",
    "Proses pengiriman pesanan hingga berstatus Dalam perjalanan.",
    "Buka kembali detail pesanan sebagai pembeli, lalu muat ulang.",
    "Status pada layar masih Belum dikirim. Seharusnya tertulis Dalam perjalanan.",
    "Catatan pengiriman dan salinan status sudah sama. Periksa tampilan riwayat.",
    "Versi aplikasi sela-1.",
]
STEPS = ["Buka pesanan reguler yang sudah dikirim.", "Bandingkan status pada halaman dengan catatan pengiriman.",
         "Status pada layar masih Belum dikirim.", "Catatan pengiriman dan salinan status sudah sama.",
         "Versi aplikasi sela-1.0.0."]


def issue(category="new", key="SEL-18"):
    return {"key": key, "fields": {"labels": [label(ID)], "status": {
        "name": "Private status", "statusCategory": {"key": category}
    }}}


def ready(r):
    path = r.url.path
    if path.endswith("/_edge/tenant_info"):
        assert "Authorization" not in r.headers
        return httpx.Response(200, json={"cloudId": CLOUD})
    if path.endswith("/mypermissions"):
        assert r.url.params["projectKey"] == "SEL"
        assert r.url.params["permissions"] == "BROWSE_PROJECTS,CREATE_ISSUES"
        return httpx.Response(200, json={"permissions": {
            k: {"havePermission": True} for k in ("BROWSE_PROJECTS", "CREATE_ISSUES")
        }})
    if path.endswith("/issue/createmeta/SEL/issuetypes"):
        return httpx.Response(200, json={"issueTypes": [
            {"id": "12", "name": "Bug", "subtask": False}, {"id": "13", "name": "Task", "subtask": False}
        ]})
    if path.endswith("/search/jql"):
        return httpx.Response(200, json={"issues": []})
    if path.endswith("/issue/SEL-18"):
        assert r.url.params["fields"] == "status"
        return httpx.Response(200, json=issue("done"))
    assert path.endswith("/issue") and r.method == "POST"
    return httpx.Response(201, json={"key": "SEL-18"})


@pytest.fixture
def setup_jira(tmp_path, monkeypatch):
    def block(*args, **kwargs):
        pytest.fail("All Jira requests must use MockTransport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", block)
    requests = []
    now = [1000]

    def build(handler=ready, env=ENV, db=tmp_path / "outbox.db"):
        def record(request):
            requests.append(request)
            assert request.method in ("GET", "POST")
            assert request.url.host in ("sela-test.atlassian.net", "api.atlassian.com")
            if request.method == "GET":
                assert request.content == b""
            return handler(request)

        return Jira.from_env(env, db, transport=httpx.MockTransport(record), clock=lambda: now[0])

    return build, requests, now


@pytest.mark.parametrize("changes", [
    {"JIRA_BASE_URL": "http://sela-test.atlassian.net"},
    {"JIRA_BASE_URL": SITE + ".example.org"}, {"JIRA_BASE_URL": SITE + "/path"},
    {"JIRA_BASE_URL": SITE + "@example.org"}, {"JIRA_BASE_URL": SITE + ":443"},
    {"JIRA_BASE_URL": "https://localhost"}, {"JIRA_BASE_URL": "https://127.0.0.1"},
    {"JIRA_BASE_URL": "https://sela-test.atlassian.net\n"}, {"JIRA_CLOUD_ID": "../other"},
    {"JIRA_PROJECT_KEY": 'SEL" OR true'}, {"JIRA_ISSUE_TYPE": "Bug\nHeader"},
    {"JIRA_EMAIL": "bad:address@example.org"}, {"JIRA_API_TOKEN": "bad\ntoken"},
    {"JIRA_API_TOKEN": ""},
])
def test_invalid_config_stays_local(setup_jira, changes):
    build, requests, _ = setup_jira
    jira = build(env={**ENV, **changes})
    assert not jira.configured and jira.preflight() == {"ok": False, "reason": "configuration"}
    assert jira.enqueue(ID, SUMMARY, STEPS)
    assert jira.status(ID)["state"] == "pending"
    assert not jira.process_one() and not requests


def test_missing_config_or_storage_does_not_prevent_startup(setup_jira, tmp_path):
    build, requests, _ = setup_jira
    disabled = build(env={})
    assert disabled.preflight()["reason"] == "disabled"
    assert disabled.enqueue(ID, SUMMARY, STEPS)
    broken = build(db=tmp_path)
    assert broken.preflight()["reason"] == "storage"
    assert not broken.enqueue(ID, SUMMARY, STEPS) and broken.status(ID)["state"] == "failed"
    assert not broken.process_one() and not requests
    jira = build()
    assert jira.enqueue(ID, SUMMARY, STEPS)
    assert not jira.process_one() and not requests
    assert not jira.accept_unbound(ID, site=SITE, project="OTHER")
    assert not jira.accept_unbound(ID, site=SITE, project="SEL", cloud_id=CLOUD)
    assert not jira.accept_unbound(ID, site="https://elsewhere.atlassian.net", project="SEL")
    assert jira.accept_unbound(ID, site=SITE, project="SEL")
    assert not jira.accept_unbound(ID, site=SITE, project="SEL") and not requests
    assert jira.process_one()


def test_archived_storefront_template_is_accepted_without_traffic(setup_jira):
    build, requests, _ = setup_jira
    jira = build()
    assert safe_line(SUMMARY, 180) and all(safe_line(step, 400) for step in LEGACY_STEPS)
    assert jira.enqueue(ID, SUMMARY, LEGACY_STEPS)
    assert not requests


@pytest.mark.parametrize("bad", [
    "user@example.org", "https://internal.host", "Kunjungi internal.example", "0812 9999 9999",
    "catatan\nrahasia", "token rahasia", "Cookie login", "@admin", "<script>", "",
    "Kata sandi lama", "API_KEY tidak aman", "sk-fake", "A" * 401, {"type": "mention"}, None,
])
def test_rejects_sensitive_or_unsupported_content(setup_jira, bad):
    build, requests, _ = setup_jira
    jira = build()
    assert not jira.enqueue(ID, bad, STEPS)
    assert not jira.enqueue(ID, SUMMARY, [bad])
    assert not jira.enqueue("customer@example.org", SUMMARY, STEPS)
    assert not jira.enqueue(ID, SUMMARY, [])
    assert not jira.process_one() and not requests


def test_persisted_templates_and_paths_are_validated_again_before_network(setup_jira):
    build, requests, _ = setup_jira
    jira = build()
    assert jira.enqueue(ID, SUMMARY, STEPS)
    with closing(sqlite3.connect(jira.db)) as db, db:
        db.execute("UPDATE jira_outbox SET payload=?", (json.dumps([SUMMARY, ["person@example.org"]]),))
    assert jira.process_one() and jira.status(ID)["state"] == "failed"
    with closing(sqlite3.connect(jira.db)) as db, db:
        db.execute("UPDATE jira_outbox SET state='sent',issue_key='../project', due=0")
    assert jira.process_one() and jira.status(ID)["key"] is None
    assert not requests


def test_preflight_and_delivery_are_separate_and_no_credentials_stored(setup_jira):
    build, requests, clock = setup_jira
    jira = build()
    assert jira.configured and jira.preflight() == {"ok": True, "reason": "ready"}
    assert len(requests) == 2 and all(r.method == "GET" for r in requests)
    requests.clear()
    assert jira.enqueue(ID, SUMMARY, STEPS)
    assert jira.enqueue(ID, "Another summary", ["Other steps"])
    assert jira.status(ID) == {"state": "pending", "key": None, "status_category": None}
    assert not requests and jira.process_one()
    post = requests[-1]
    auth = base64.b64encode(b"tara@example.org:fake-test-only-token").decode()
    assert post.headers["Authorization"] == "Basic " + auth
    assert str(post.url) == SITE + "/rest/api/3/issue"
    assert json.loads(post.content) == {"fields": {
        "project": {"key": "SEL"}, "issuetype": {"id": "12"}, "summary": SUMMARY, "labels": [label(ID)],
        "description": {"type": "doc", "version": 1, "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": line}]} for line in STEPS
        ]},
    }}
    assert jira.status(ID) == {"state": "sent", "key": "SEL-18", "status_category": None}
    assert not build().process_one()
    assert len(requests) == 3
    clock[0] += 31
    assert build().process_one()
    assert jira.status(ID) == {"state": "sent", "key": "SEL-18", "status_category": "done"}
    assert jira.enqueue(ID, SUMMARY, STEPS) and not jira.process_one()
    assert [r.method for r in requests] == ["GET", "GET", "POST", "GET"]
    with closing(sqlite3.connect(jira.db)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        saved = repr(db.execute("SELECT * FROM jira_outbox").fetchall())
    for secret in (auth, ENV["JIRA_API_TOKEN"], ENV["JIRA_EMAIL"], "Private status"):
        assert secret not in saved + repr(jira) + repr(jira.status(ID)) + post.content.decode()
    assert ID not in post.content.decode()


def test_scoped_token_checks_cloud_id_without_credentials(setup_jira):
    build, requests, _ = setup_jira
    env = {**ENV, "JIRA_CLOUD_ID": CLOUD, "JIRA_ISSUE_TYPE": "Task"}
    mismatch = build(env={**env, "JIRA_CLOUD_ID": CLOUD[:-1] + "5"})
    assert mismatch.preflight() == {"ok": False, "reason": "site_mismatch"}
    assert len(requests) == 1 and "authorization" not in requests[0].headers
    jira = build(env=env)
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    assert len(requests) == 5
    for r in requests[2:]:
        assert str(r.url).startswith(f"https://api.atlassian.com/ex/jira/{CLOUD}/rest/api/3/")
        assert "authorization" in r.headers
    assert json.loads(requests[-1].content)["fields"]["issuetype"] == {"id": "13"}


@pytest.mark.parametrize("code,reason", [(401, "authentication"), (403, "permission"), (404, "not_found"),
                                        (302, "rejected"), (400, "rejected")])
def test_preflight_rejections_do_not_follow_redirects_or_post(setup_jira, code, reason):
    build, requests, _ = setup_jira
    jira = build(lambda _: httpx.Response(code, text="sensitive error", headers={"Location": "https://example.org/"}))
    assert jira.preflight() == {"ok": False, "reason": reason}
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    assert jira.status(ID) == {"state": "failed", "key": None, "status_category": None}
    assert len(requests) == 2 and all(r.method == "GET" for r in requests)
    assert not jira.retry_failed(ID) and not jira.process_one()


def test_permissions_must_be_boolean_and_type_must_exist(setup_jira):
    build, requests, _ = setup_jira
    bad = {"permissions": {k: {"havePermission": "true"} for k in ("BROWSE_PROJECTS", "CREATE_ISSUES")}}
    assert build(lambda _: httpx.Response(200, json=bad)).preflight()["reason"] == "permission"
    assert build(env={**ENV, "JIRA_ISSUE_TYPE": "Wrong"}).preflight()["reason"] == "issue_type"
    assert all(r.method == "GET" for r in requests)


def test_throttle_applies_across_incidents_and_survives_restart(setup_jira):
    build, requests, clock = setup_jira
    jira = build(lambda _: httpx.Response(429, headers={"Retry-After": "300"}))
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.enqueue(OTHER, SUMMARY, STEPS)
    assert jira.process_one() and jira.status(ID)["state"] == "pending"
    clock[0] += 299
    assert not build().process_one() and len(requests) == 1
    clock[0] += 1
    assert build().process_one() and jira.status(OTHER)["state"] == "sent"


def test_only_a_failed_connection_before_post_allows_retry(setup_jira):
    build, requests, clock = setup_jira

    def blocked(r):
        if r.method == "POST":
            raise httpx.ConnectTimeout("No connection")
        return ready(r)

    jira = build(blocked)
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    assert jira.status(ID)["state"] == "pending"
    assert not build().process_one()
    clock[0] += 61
    assert build().process_one() and jira.status(ID)["state"] == "sent"
    assert requests[-1].method == "POST"


@pytest.mark.parametrize("mode", ["timeout", "5xx", "malformed", "wrong_project", "rate", "lost", "large"])
def test_uncertain_post_never_repeats_only_reconciles(setup_jira, mode):
    build, requests, clock = setup_jira

    def uncertain(r):
        if r.method != "POST":
            return ready(r)
        if mode == "timeout":
            raise httpx.ReadTimeout("lost")
        if mode == "lost":
            raise httpx.WriteError("unknown")
        return {"5xx": httpx.Response(503), "malformed": httpx.Response(201, text="oops"),
                "wrong_project": httpx.Response(201, json={"key": "WRONG-1"}),
                "rate": httpx.Response(429), "large": httpx.Response(201, content=b"x" * 300000)}[mode]

    jira = build(uncertain)
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    assert jira.status(ID)["state"] == "unknown"
    assert not jira.retry_failed(ID)
    for results in ([], [issue(), issue(key="SEL-19")], [issue(key="XX-1")], [{"key": "SEL-18"}]):
        clock[0] += 5000
        assert build(lambda _: httpx.Response(200, json={"issues": results})).process_one()
        assert jira.status(ID)["state"] == "unknown"
    clock[0] += 5000
    assert build(lambda _: httpx.Response(200, json={"issues": [issue("indeterminate")]})).process_one()
    assert jira.status(ID) == {"state": "sent", "key": "SEL-18", "status_category": "indeterminate"}
    assert sum(r.method == "POST" for r in requests) == 1
    assert all(r.url.path.endswith("/search/jql") and label(ID) in r.url.params["jql"] for r in requests[3:])


def test_restart_after_crash_and_concurrent_workers_do_not_duplicate(setup_jira):
    build, requests, clock = setup_jira
    entered, resume = Event(), Event()

    def crash(r):
        if r.method == "POST":
            entered.set()
            assert resume.wait(5)
            raise SystemExit()
        return ready(r)

    jira = build(crash)
    assert jira.enqueue(ID, SUMMARY, STEPS)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(jira.process_one)
        assert entered.wait(5)
        assert build().enqueue(ID, SUMMARY, STEPS)
        assert not pool.submit(build().process_one).result()
        resume.set()
        with pytest.raises(SystemExit):
            first.result()
    assert build().status(ID)["state"] == "unknown"
    clock[0] += 121
    assert build().process_one()
    assert requests[-1].url.path.endswith("/search/jql")
    assert sum(r.method == "POST" for r in requests) == 1


@pytest.mark.parametrize("changes", [
    {"JIRA_PROJECT_KEY": "OTHER"}, {"JIRA_BASE_URL": "https://elsewhere.atlassian.net"},
    {"JIRA_CLOUD_ID": CLOUD}, {"JIRA_EMAIL": "other@example.org"},
])
def test_destination_change_never_moves_existing_incidents(setup_jira, changes):
    build, requests, _ = setup_jira
    old = build()
    assert old.enqueue(ID, SUMMARY, STEPS)
    changed = build(env={**ENV, **changes})
    assert not changed.enqueue(ID, SUMMARY, STEPS)
    assert not changed.process_one() and not requests
    assert old.process_one()
    assert changed.status(ID)["key"] is None
    assert not changed.retry_failed(ID)


def test_explicit_recovery_after_rejection_only(setup_jira):
    build, requests, _ = setup_jira
    initial = build(lambda r: ready(r) if r.method == "GET" else httpx.Response(401, text="private"))
    assert initial.enqueue(ID, SUMMARY, STEPS) and initial.process_one()
    assert initial.status(ID)["state"] == "failed"
    corrected = build(env={**ENV, "JIRA_API_TOKEN": "new-example-token"})
    assert not corrected.process_one()
    assert corrected.retry_failed(ID) and not corrected.retry_failed(ID)
    assert corrected.process_one() and not corrected.retry_failed(ID)
    assert corrected.status(ID)["state"] == "sent"
    assert sum(r.method == "POST" for r in requests) == 2


def test_stale_preflight_worker_loses_claim_before_it_can_post(setup_jira):
    build, requests, clock = setup_jira
    started, resume = Event(), Event()

    def slow(r):
        if r.url.path.endswith("/mypermissions"):
            started.set()
            assert resume.wait(5)
        return ready(r)

    original = build(slow)
    assert original.enqueue(ID, SUMMARY, STEPS)
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(original.process_one)
        assert started.wait(5)
        clock[0] += 121
        assert build().process_one()
        resume.set()
        assert task.result()
    assert original.status(ID)["state"] == "sent"
    assert sum(r.method == "POST" for r in requests) == 1


def test_poll_does_not_reveal_foreign_issue_or_force_completion(setup_jira):
    build, _, clock = setup_jira
    jira = build(lambda r: ready(r) if r.method == "GET" else httpx.Response(201, json=issue("done")))
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    assert jira.status(ID)["status_category"] is None
    for response in (httpx.Response(200, json=issue("done", "SEL-19")), httpx.Response(401),
                     httpx.Response(200, json=issue("private status"))):
        clock[0] += 5000
        assert build(lambda _: response).process_one()
        assert jira.status(ID) == {"state": "sent", "key": "SEL-18", "status_category": None}


def test_passive_poll_tracks_changed_category_and_increases_wait(setup_jira):
    build, requests, clock = setup_jira
    jira = build()
    assert jira.enqueue(ID, SUMMARY, STEPS) and jira.process_one()
    for status, expected, interval in [("new", "new", 30), ("new", "new", 30),
                                       ("in-flight", "indeterminate", 60), ("completed", "done", 30)]:
        clock[0] += interval - 1
        assert not jira.process_one()
        clock[0] += 1
        assert build(lambda _: httpx.Response(200, json=issue(status))).process_one()
        assert jira.status(ID)["status_category"] == expected
    assert sum(r.method == "POST" for r in requests) == 1
