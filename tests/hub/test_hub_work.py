"""Projects, tickets, problems and proposals through the API."""
import random
import subprocess
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tara.ai import triage
from tara.ai.base import ModelError
from tara.core import flow, jobs
from tara.core.db import pack
from tara.core.web import Refused, sign_frame
from tara.hub import alerts
from tara.intake import reports

from .test_hub_helpers import SECRET, World, shop, world  # noqa: F401


# Team

def test_last_owner_and_ended_sessions(shop):
    for method, path, body in (("PATCH", "/team/US-Ani", {"role": "it"}), ("DELETE", "/team/US-Ani", {})):
        assert shop.owner.no(409, method, path, body)["code"] == "last_owner"
    changed = shop.owner.ok("PATCH", "/team/US-Budi", {"role": "owner"})
    assert changed["role"] == "owner" and changed["projects"] is None
    shop.dev.no(401, "GET", "/projects")
    budi = shop.sign_in("A", "Budi")
    code = budi.ok("POST", "/team/invites", {"role": "owner", "projects": None})["code"]
    shop.owner.ok("DELETE", "/team/US-Budi")
    budi.no(401, "GET", "/projects")
    # A removed owner cannot come back through a link they made for themselves.
    shop.guest().no(404, "GET", "/invites/" + code)
    assert [m["name"] for m in shop.owner.ok("GET", "/team")["members"]] == ["Ani", "Citra"]


def test_contact_moves_when_a_person_loses_the_project(shop):
    other = shop.project("A", shop.owner, "Gudang")
    shop.owner.ok("PATCH", "/projects/" + shop.p, {"contact_id": "US-Citra"})
    shop.owner.ok("PATCH", "/team/US-Citra", {"projects": [other]})
    assert shop.owner.ok("GET", "/projects/" + shop.p)["contact"]["id"] == "US-Ani"
    assert shop.owner.no(409, "PATCH", "/projects/" + shop.p, {"contact_id": "US-Citra"})["code"] == "contact"
    assert shop.owner.no(422, "PATCH", "/team/US-Citra", {"projects": []})
    shop.owner.ok("PATCH", "/projects/" + other, {"contact_id": "US-Citra"})
    shop.owner.ok("DELETE", "/team/US-Citra")
    assert shop.owner.ok("GET", "/projects/" + other)["contact"]["id"] == "US-Ani"


def test_role_change_between_check_and_write(shop, monkeypatch):
    """The write transaction notices access that was withdrawn after the request was let in."""
    from tara.hub import accounts
    real = accounts.scramble

    def demote(*args):
        shop.run("UPDATE memberships SET role='it' WHERE user_id='US-Budi'")
        return real(*args)
    monkeypatch.setattr(accounts, "scramble", demote)
    assert shop.dev.no(409, "POST", "/reauth", {"password": "kuda baterai jepit"})["code"] == "changed"


# Projects

def test_project_settings(shop):
    made = shop.owner.ok("POST", "/projects", {"name": "Gudang", "origin": "HTTPS://Gudang.example:443/"})
    path = "/projects/" + made["id"]
    assert made["origins"] == ["https://gudang.example"] and made["status"] == "waiting" and made["code_access"] == "off"
    assert made["site_key"] in made["snippet"] and made["report_url"].endswith("/r/" + made["site_key"])
    shop.owner.no(422, "POST", "/projects", {"name": "X", "origin": "https://a.id"})
    assert "alamat" in shop.owner.no(422, "POST", "/projects", {"name": "Toko", "origin": "toko"})["detail"]
    for bad in ({"ticket_cap": 0}, {"ticket_cap": 5001}, {"budget_usd": -1}, {"budget_usd": 51}, {"name": None},
                {"code_access": "semua"}, {"site_key": "x"}, {"capture_errors": 1}):
        shop.owner.no(422, "PATCH", path, bad)
    changed = shop.owner.ok("PATCH", path, {"name": "Gudang 2", "ticket_cap": 5, "budget_usd": 1, "capture_errors": False})
    assert (changed["name"], changed["ticket_cap"], changed["budget_usd"], changed["capture_errors"]) == ("Gudang 2", 5, 1, False)
    assert shop.owner.no(409, "PATCH", path, {"code_access": "cloud"})["code"] == "repo"
    assert shop.owner.ok("POST", path + "/origins", {"origin": "http://b.id"}) == ["https://gudang.example", "http://b.id"]
    assert len(shop.owner.ok("POST", path + "/origins", {"origin": "http://b.id"})) == 2
    assert shop.owner.ok("DELETE", path + "/origins", {"origin": "https://gudang.example"}) == ["http://b.id"]
    assert shop.owner.no(409, "DELETE", path + "/origins", {"origin": "http://b.id"})["code"] == "last_origin"
    shop.run("UPDATE installs SET script_at=1,origin_at=1 WHERE project_id=?", made["id"])
    assert shop.owner.ok("GET", path)["status"] == "connected"
    rotated = shop.owner.ok("POST", path + "/key", {"action": "rotate"})
    assert rotated["site_key"] != made["site_key"] and rotated["status"] == "waiting"


def test_code_access_needs_reauth_only_to_open(shop):
    path, late = "/projects/" + shop.p, shop.sign_in("A", "Ani", reauth=0)
    late.ok("PATCH", path, {"name": "Toko Baru", "code_access": "cloud"})
    late.ok("PATCH", path, {"code_access": "off"})
    assert late.no(403, "PATCH", path, {"code_access": "local"})["code"] == "reauth"


def test_identity_secret_is_shown_once_and_check_code_is_hashed(shop):
    path = "/projects/" + shop.p
    secret = shop.owner.ok("POST", path + "/identity", {"action": "rotate"})["secret"]
    check = shop.dev.ok("POST", path + "/check")
    assert check["url"] == "https://toko.example/?tara_check=" + check["code"]
    project = shop.owner.call("GET", path)
    assert secret not in project.text and project.json()["identity_enabled"]
    assert check["code"] not in str(tuple(shop.one("SELECT * FROM installs WHERE project_id=?", shop.p)))
    assert secret not in shop.one("SELECT group_concat(action||target||detail) FROM audit")
    assert shop.owner.ok("POST", path + "/identity", {"action": "disable"}) == {"secret": None}
    assert shop.it.ok("GET", path + "/install")["script"] == {"ok": False, "at": None}


def test_notes(shop):
    path = f"/projects/{shop.p}/notes"
    note = shop.it.ok("POST", path, {"title": "Jam buka", "body": "Buka pukul 9."})
    assert shop.dev.ok("PATCH", f"{path}/{note['id']}", {"body": "Buka pukul 10."})["title"] == "Jam buka"
    assert shop.it.no(422, "POST", path, {"title": "Kunci", "body": "api_key = 'a1b2c3d4e5'"})["code"] == "secret"
    shop.it.no(422, "POST", path, {"title": "ab", "body": "x" * 5})
    shop.it.no(422, "POST", path, {"title": "abc", "body": "x" * 801})
    for number in range(29):
        shop.run("INSERT INTO notes VALUES(?,?,'Judul','Isi',1)", f"N{number}", shop.p)
    assert shop.it.no(409, "POST", path, {"title": "Lebih", "body": "Satu lagi"})["code"] == "limit"
    shop.it.ok("DELETE", f"{path}/{note['id']}")
    assert len(shop.it.ok("GET", path)) == 29


def test_delete_project_removes_its_data(shop):
    keep = shop.project("A", shop.owner, "Gudang")
    fani = shop.user("A", "Fani", "it", [shop.p])
    shop.run("INSERT INTO calls(project_id,day,task,route,model,reserved,created) VALUES(?,'2027-01-15','x','x','x',0.1,1)", shop.p)
    assert shop.owner.ok("GET", "/projects/" + shop.p)["spent_today_usd"] == 0.1
    assert shop.owner.no(422, "DELETE", "/projects/" + shop.p, {"confirm": "toko"})["code"] == "confirm"
    shop.owner.ok("DELETE", "/projects/" + shop.p, {"confirm": "Toko Ani"})
    for table in ("tickets", "signals", "problems", "proposals", "events", "repos"):
        assert shop.one(f"SELECT count(*) FROM {table}") == 0, table
    assert shop.one("SELECT count(*) FROM calls WHERE project_id IS NULL") == 1
    # An emptied list must not turn into "every project".
    assert fani.ok("GET", "/projects") == []
    assert [p["id"] for p in shop.owner.ok("GET", "/projects")] == [keep]


# Tickets

def test_queue_filters_pages_and_search(shop):
    for number in range(55):
        shop.ticket("A", shop.p, f"TK-A{number:02}", status="explained", message=f"Laporan {number}")
    first = shop.it.ok("GET", "/tickets")
    assert len(first["items"]) == 50 and first["items"][0]["id"] == "TK-A54"
    rest = shop.it.ok("GET", "/tickets?before=" + first["next"])
    assert [t["id"] for t in rest["items"]] == [f"TK-A{n:02}" for n in range(4, -1, -1)] + ["TK-1"] and rest["next"] is None
    assert [t["id"] for t in shop.it.ok("GET", "/tickets?status=todo")["items"]] == ["TK-1"]
    assert shop.it.ok("GET", "/tickets?status=waiting")["items"] == []
    assert len(shop.it.ok("GET", "/tickets?status=done&project=" + shop.p)["items"]) == 50
    assert [t["id"] for t in shop.it.ok("GET", "/tickets?q=laporan 54")["items"]] == ["TK-A54"]
    assert shop.it.ok("GET", "/tickets?q=%25")["items"] == [] == shop.it.ok("GET", "/tickets?q=_____________________")["items"]
    shop.it.no(422, "GET", "/tickets?before=1 OR 1=1")
    shop.it.no(422, "GET", "/tickets?status=semua")


def test_unread_is_personal_and_returns_with_news(shop):
    unread = lambda person: person.ok("GET", "/tickets")["items"][0]["unread"]
    assert unread(shop.it) and shop.it.ok("GET", "/projects")[0]["unread"] == 1
    assert shop.it.ok("GET", "/tickets/TK-1")["unread"] is False
    assert not unread(shop.it) and unread(shop.dev)
    shop.now += 5
    shop.it.ok("POST", "/tickets/TK-1/note", {"body": "Sudah saya cek"})
    assert not unread(shop.it)
    shop.run("UPDATE tickets SET updated=?", shop.now + 10)
    assert unread(shop.it)


def test_reply_is_public_and_note_is_not(shop):
    shop.it.ok("POST", "/tickets/TK-1/reply", {"body": "Sedang kami cek.\u200b"})
    detail = shop.it.ok("POST", "/tickets/TK-1/note", {"body": "Kasir 2 juga kena"})
    assert [(e["kind"], e["text"], e["public"], e["actor"]) for e in detail["timeline"][-2:]] == [
        ("reply", "Sedang kami cek.", True, "Citra"), ("note", "Kasir 2 juga kena", False, "Citra")]
    shop.it.no(422, "POST", "/tickets/TK-1/reply", {"body": " \u200b "})
    shop.it.no(422, "POST", "/tickets/TK-1/reply", {"body": "x" * 2001})


def test_developer_sees_evidence_and_it_does_not(shop):
    shop.run("UPDATE tickets SET similar_id=?", shop.pb)
    dev, it = shop.dev.ok("GET", "/tickets/TK-1"), shop.it.ok("GET", "/tickets/TK-1")
    assert SECRET in dev["signals"]["errors"][0]["stack"] and dev["problem"]["proposal_id"] == "PR-1" and dev["similar"]
    assert it["signals"]["errors"][0] == {"message": "TypeError", "stack": None, "at": "2026-12-23T00:00:00Z"}
    assert it["similar"] is None and it["signals"]["requests"][0]["status"] == 500


def test_routing(shop):
    shop.ticket("A", shop.p, "TK-2", status="received", signature="POST /api/pay 500")
    shop.ticket("A", shop.p, "TK-3", status="received", signature="POST /api/pay 500")
    with shop.db.write() as db:
        flow.enqueue(db, 1, "triage", "TK-2", "A", shop.p)
    path = "/tickets/TK-2/route"
    shop.it.no(422, "POST", path, {"to": "explained"})
    shop.it.no(422, "POST", path, {"to": "it", "note_id": "x"})
    assert shop.one("SELECT state FROM jobs WHERE ref='TK-2'") == "queued"
    one = shop.it.ok("POST", path, {"to": "code", "body": "Terjadi di kasir"})
    assert one["status"] == "code" and one["timeline"][-1]["text"] == "Terjadi di kasir"
    # A late triage answer must not overrule a person.
    assert shop.one("SELECT state FROM jobs WHERE ref='TK-2'") == "cancelled"
    assert shop.it.ok("POST", "/tickets/TK-3/route", {"to": "code"})["problem_id"] == one["problem_id"]
    note = shop.it.ok("POST", f"/projects/{shop.p}/notes", {"title": "Bayar", "body": "Coba muat ulang."})
    answered = shop.it.ok("POST", path, {"to": "explained", "note_id": note["id"]})
    assert answered["status"] == "explained" and answered["outcome_note"] == "Coba muat ulang."
    assert shop.one("SELECT answer_kind FROM tickets WHERE id='TK-2'") == "note"
    assert shop.it.ok("POST", path, {"to": "explained", "body": "Sudah normal"})["outcome_note"] == "Sudah normal"
    shop.dev.ok("POST", f"/problems/{one['problem_id']}/release")
    assert shop.it.no(409, "POST", "/tickets/TK-3/route", {"to": "it"})["code"] == "state"


def written(shop, key, text="Masih tidak bisa"):
    """The holder of the receipt writes a message."""
    with shop.db.write() as db:
        flow.wrote(db, shop.now, db.execute("SELECT * FROM tickets WHERE id=?", (key,)).fetchone(), text)


def lists(shop):
    return {status: [t["id"] for t in shop.it.ok("GET", "/tickets?status=" + status)["items"]] for status in ("todo", "waiting", "done")}


@pytest.fixture
def sent(shop, monkeypatch):
    """Alerts are on and every message is kept here."""
    texts = []
    monkeypatch.setattr(alerts, "send", lambda ctx, project, text: texts.append(text))
    shop.run("UPDATE projects SET alert_url='https://hooks.slack.com/services/T0/B0/abcdefghij'")
    return texts


def announce(shop):
    while alerts.pending(shop.ctx):
        pass


@pytest.mark.parametrize("status", ["explained", "closed"])
def test_a_reply_to_an_answer_returns_to_the_queue(shop, sent, status):
    shop.ticket("A", shop.p, "TK-2", status=status, answer_kind="staff", answer="Coba muat ulang.")
    announce(shop)
    sent.clear()
    assert "TK-2" in lists(shop)["done"]
    shop.now += 5
    written(shop, "TK-2")
    detail = shop.it.ok("GET", "/tickets/TK-2")
    assert detail["status"] == "it" and detail["outcome_note"] == "Coba muat ulang." and "TK-2" in lists(shop)["todo"]
    announce(shop)
    assert len(sent) == 1 and "TK-2 menunggu diperiksa petugas" in sent[0]


@pytest.mark.parametrize("days,status", [(0, "released"), (14, "unconfirmed")])
def test_a_reply_after_a_release_waits_for_an_answer(shop, sent, days, status):
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    written(shop, "TK-1", "Tombolnya di mana?")
    with shop.db.write() as db:
        flow.expire(db, shop.now + days * 86400)
    row = shop.it.ok("GET", "/tickets?status=todo")["items"][0]
    assert (row["id"], row["status"], row["unread"]) == ("TK-1", status, True)
    assert lists(shop) == {"todo": ["TK-1"], "waiting": [], "done": []}
    assert shop.it.ok("GET", "/projects/" + shop.p)["open"] == 1
    written(shop, "TK-1", "Halo?")
    announce(shop)
    assert len(sent) == 1 and "menunggu balasan petugas" in sent[0]
    shop.it.ok("POST", "/tickets/TK-1/reply", {"body": "Di pojok kanan atas"})
    assert lists(shop)["todo"] == []


def test_an_alert_when_a_released_fix_fails(shop, sent):
    shop.ticket("A", shop.p, "TK-2")
    shop.dev.ok("POST", "/tickets/TK-2/link", {"problem_id": shop.pb})
    announce(shop)
    assert len(sent) == 2
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    with shop.db.write() as db:
        flow.confirm(db, shop.now, db.execute("SELECT * FROM tickets WHERE id='TK-2'").fetchone(), False)
    announce(shop)
    # One failed fix is one message, however many reports it covers.
    assert len(sent) == 3 and "TK-2 perlu perbaikan kode" in sent[2]


@pytest.mark.parametrize("released", [True, False])
def test_reports_that_came_during_the_repair_are_not_announced_again(shop, sent, released):
    announce(shop)
    shop.dev.ok("POST", "/proposals/PR-1/approve", shop.exact)
    for key in ("TK-2", "TK-3"):
        shop.ticket("A", shop.p, key)
        shop.dev.ok("POST", f"/tickets/{key}/link", {"problem_id": shop.pb})
    announce(shop)
    assert len(sent) == 1
    if released:
        shop.dev.ok("POST", f"/problems/{shop.pb}/release")
        with shop.db.write() as db:
            flow.confirm(db, shop.now, db.execute("SELECT * FROM tickets WHERE id='TK-2'").fetchone(), False)
    else:
        shop.dev.ok("POST", f"/problems/{shop.pb}/reopen", {"reason": "Uji otomatis gagal", "from": "fixing"})
    announce(shop)
    assert [text.split()[3] for text in sent[1:]] == (["TK-2"] if released else [])
    assert {t["status"] for t in shop.it.ok("GET", "/tickets")["items"]} == {"code"}


def confirmed(shop, key, works=True):
    with shop.db.write() as db:
        flow.confirm(db, shop.now, db.execute("SELECT * FROM tickets WHERE id=?", (key,)).fetchone(), works)


@pytest.mark.parametrize("settle", ["yes", "check"])
def test_the_outcome_of_a_fix_does_not_answer_a_message(shop, sent, settle):
    path = f"/problems/{shop.pb}/"
    shop.dev.ok("POST", path + "release")
    written(shop, "TK-1", "Uang saya terpotong dua kali")
    if settle == "yes":
        confirmed(shop, "TK-1")
    else:
        shop.dev.ok("POST", path + "verify", {"note": "Sudah diuji di kasir"})
    assert lists(shop)["todo"] == ["TK-1"] and shop.it.ok("GET", "/tickets/TK-1")["status"] == "verified"
    announce(shop)
    assert len(sent) == 1 and "menunggu balasan petugas" in sent[0]
    shop.it.ok("POST", "/tickets/TK-1/reply", {"body": "Uangnya sudah kami kembalikan"})
    assert lists(shop)["done"] == ["TK-1"]


def test_an_automatic_link_to_a_released_problem_does_not_answer_a_message(shop, sent):
    """The reporter wrote before triage ended, and the problem was released in between. No person has read that message."""
    key = "POST /api/pay 500"
    shop.run("UPDATE problems SET signature=? WHERE id=?", key, shop.pb)
    for ticket in ("TK-2", "TK-3"):
        shop.ticket("A", shop.p, ticket, status="received")
    written(shop, "TK-2", "Uang saya terpotong dua kali")
    shop.now += 5
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    with shop.db.write() as db:
        for ticket in ("TK-2", "TK-3"):
            flow.to_problem(db, shop.now, db.execute("SELECT * FROM tickets WHERE id=?", (ticket,)).fetchone(), title="", signature=key)
    assert lists(shop) == {"todo": ["TK-2"], "waiting": ["TK-3", "TK-1"], "done": []}
    announce(shop)
    assert len(sent) == 1 and "TK-2 menunggu balasan petugas" in sent[0]


def test_a_colleague_called_tara_is_a_person(shop):
    tara = shop.user("A", "Tara", "developer")
    written(shop, "TK-1", "Tolong cepat ya")
    tara.ok("POST", f"/problems/{shop.pb}/release")
    assert lists(shop)["waiting"] == ["TK-1"]


def test_an_answered_report_waits_for_its_reporter(shop, sent):
    shop.ticket("A", shop.p, "TK-2")
    announce(shop)
    sent.clear()
    shop.it.ok("POST", "/tickets/TK-2/reply", {"body": "Coba cek menu Cuti"})
    shop.it.ok("POST", "/tickets/TK-2/note", {"body": "Menunggu kabar"})
    assert lists(shop) == {"todo": ["TK-1"], "waiting": ["TK-2"], "done": []}
    assert shop.it.ok("GET", "/projects/" + shop.p)["open"] == 2
    written(shop, "TK-2", "Masih kosong")
    written(shop, "TK-2", "Halo?")
    assert lists(shop)["todo"] == ["TK-2", "TK-1"]
    announce(shop)
    assert len(sent) == 1 and "TK-2 menunggu diperiksa petugas" in sent[0]
    # An older reply does not hide a report that a colleague hands over later.
    shop.it.ok("POST", "/tickets/TK-2/reply", {"body": "Kami teruskan"})
    assert lists(shop)["waiting"] == ["TK-2"]
    shop.dev.ok("POST", "/tickets/TK-2/route", {"to": "it"})
    assert lists(shop)["todo"] == ["TK-2", "TK-1"]


def test_an_open_problem_stays_in_the_list_after_its_reporter_said_yes(shop):
    path = f"/problems/{shop.pb}/"
    shop.dev.ok("POST", path + "release")
    confirmed(shop, "TK-1")
    assert lists(shop)["done"] == ["TK-1"]
    shop.dev.ok("POST", path + "reopen", {"reason": "Gagal di toko lain", "from": "verified"})
    (row,) = shop.it.ok("GET", "/tickets?status=todo")["items"]
    assert (row["id"], row["status"], row["problem_status"]) == ("TK-1", "verified", "open")
    assert shop.it.ok("GET", "/projects/" + shop.p)["open"] == 1
    # Another report on the same problem is enough.
    shop.ticket("A", shop.p, "TK-2")
    shop.dev.ok("POST", "/tickets/TK-2/link", {"problem_id": shop.pb})
    assert lists(shop) == {"todo": ["TK-2"], "waiting": [], "done": ["TK-1"]}


def test_still_broken_while_the_problem_is_being_fixed(shop, sent):
    path = f"/problems/{shop.pb}/"
    announce(shop)
    shop.dev.ok("POST", path + "release")
    confirmed(shop, "TK-1")
    shop.dev.ok("POST", path + "reopen", {"reason": "Gagal di toko lain", "from": "verified"})
    shop.dev.ok("POST", path + "take")
    confirmed(shop, "TK-1", False)
    assert shop.it.ok("GET", "/tickets/TK-1")["status"] == "fixing"
    announce(shop)
    assert len(sent) == 2 and "TK-1 masih bermasalah menurut pelapor" in sent[1]


def test_a_message_that_crosses_a_reading_is_unread(shop):
    unread = lambda: shop.it.ok("GET", "/tickets")["items"][0]["unread"]
    before = shop.now
    shop.now += 5
    shop.it.ok("GET", "/tickets/TK-1")
    assert not unread()
    # The reporter's request took its time before the staff read, or the clock was set back.
    shop.now = before - 60
    written(shop, "TK-1")
    assert unread()
    seen = shop.it.ok("GET", "/tickets/TK-1")
    assert not unread()
    shop.dev.ok("POST", "/tickets/TK-1/note", {"body": "Kasir 2"})
    assert unread() and shop.it.ok("GET", "/tickets/TK-1")["updated_at"] > seen["updated_at"]


def test_the_history_keeps_what_the_reporter_was_told(shop):
    shop.ticket("A", shop.p, "TK-2")
    shop.it.ok("POST", "/tickets/TK-2/route", {"to": "explained", "body": "Tekan Ctrl dan tanda tambah."})
    again = shop.it.ok("POST", "/tickets/TK-2/route", {"to": "it"})
    assert [e["public"] for e in again["timeline"] if "Tekan Ctrl dan tanda tambah." in e["text"]] == [False]


def test_installation_tests_wait_for_nobody(shop):
    shop.ticket("A", shop.p, "TK-UJI", status="received", test=1)
    assert lists(shop) == {"todo": ["TK-1"], "waiting": [], "done": ["TK-UJI"]}


def test_close_and_link(shop):
    shop.ticket("A", shop.p, "TK-2")
    linked = shop.dev.ok("POST", "/tickets/TK-2/link", {"problem_id": shop.pb})
    assert linked["problem"]["reports"] == 2 and linked["status"] == "code"
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    # Repeating a link is not news that the release failed.
    assert shop.dev.ok("POST", "/tickets/TK-2/link", {"problem_id": shop.pb})["status"] == "released"
    other = shop.project("A", shop.owner, "Gudang")
    shop.ticket("A", other, "TK-3")
    assert shop.dev.no(404, "POST", "/tickets/TK-3/link", {"problem_id": shop.pb})["code"] == "missing"
    shop.it.no(422, "POST", "/tickets/TK-3/close", {"reason": "x"})
    closed = shop.it.ok("POST", "/tickets/TK-3/close", {"reason": "Laporan ganda"})
    assert closed["status"] == "closed" and closed["outcome_note"] == "Laporan ganda"
    assert shop.it.no(409, "POST", "/tickets/TK-3/close", {"reason": "Lagi"})["code"] == "state"


def test_a_merge_does_not_undo_a_decision(shop):
    shop.ticket("A", shop.p, "TK-2")
    pb = fresh(shop)
    shop.dev.ok("POST", f"/problems/{pb}/close", {"reason": "Berasal dari ekstensi browser"})
    link = lambda ticket, problem, status: getattr(shop.dev, "ok" if status == 200 else "no")(
        *(() if status == 200 else (status,)), "POST", f"/tickets/{ticket}/link", {"problem_id": problem})
    assert "Buka lagi dulu" in link("TK-2", pb, 409)["detail"]
    assert link("TK-7", pb, 200)["status"] == "closed"
    assert shop.dev.ok("GET", "/problems/" + pb)["status"] == "closed"
    # The reporter said yes to the fix of one problem. That says nothing about another one.
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    confirmed(shop, "TK-1")
    other = fresh(shop, "TK-8")
    assert link("TK-1", other, 409)["code"] == "state"
    assert shop.it.ok("GET", "/tickets/TK-1")["status"] == "verified"
    # An answer by staff may still turn out to be a known fault.
    shop.it.ok("POST", "/tickets/TK-2/route", {"to": "explained", "body": "Sudah normal"})
    assert link("TK-2", other, 200)["status"] == "code"


# Problems

def fresh(shop, key="TK-7", project=None):
    shop.ticket("A", project or shop.p, key)
    return shop.problem("A", project or shop.p, key, title="Masalah lain")


def test_analyse_starts_once_and_can_be_cancelled(shop):
    pb = fresh(shop)
    job = shop.dev.ok("POST", f"/problems/{pb}/analyse", {"instruction": "Lihat keranjang, hubungi a@b.id"})
    assert job["state"] == "queued" and job["kind"] == "analysis"
    row = shop.one("SELECT input,ref,requested_by,project_id FROM jobs")
    assert tuple(row) == ('{"instruction":"Lihat keranjang, hubungi [email disamarkan]"}', pb, "US-Budi", shop.p)
    detail = shop.dev.ok("GET", "/problems/" + pb)
    assert detail["status"] == "analysing" and detail["job"]["id"] == job["id"] and not detail["can_analyse"]["ok"]
    assert "berjalan" in shop.dev.no(409, "POST", f"/problems/{pb}/analyse")["detail"]
    assert shop.dev.no(409, "POST", f"/problems/{pb}/release")["code"] == "state"
    assert shop.dev.ok("POST", f"/jobs/{job['id']}/cancel")["state"] == "cancelled"
    assert shop.dev.no(409, "POST", f"/jobs/{job['id']}/cancel")["code"] == "state"
    assert shop.dev.ok("GET", "/problems/" + pb)["can_analyse"] == {"ok": True, "reason": None}
    shop.dev.no(422, "POST", f"/problems/{pb}/analyse", {"instruction": "x" * 501})
    assert shop.dev.no(422, "POST", f"/problems/{pb}/analyse", {"instruction": "password = 'hunter2x'"})["code"] == "secret"


def test_triage_cannot_be_cancelled(shop):
    with shop.db.write() as db:
        key = flow.enqueue(db, 1, "triage", "TK-1", "A", shop.p)
    shop.dev.no(404, "POST", f"/jobs/{key}/cancel")


@pytest.mark.parametrize("change,word", [
    ("UPDATE projects SET code_access='off'", "Akses kode"), ("DELETE FROM repos", "belum terhubung"), ("STOP", "dihentikan"),
    ("ROUTE", "model cloud"), ("THREE", "3 usulan")])
def test_analyse_says_why_not(tmp_path, change, word):
    shop = World(tmp_path, cloud_route="off" if change == "ROUTE" else "scripted")
    org = shop.org("A")
    dev = shop.user(org, "Budi", "developer")
    shop.p = shop.project(org, dev, access="cloud", repo=True)
    pb = fresh(shop)
    if change == "STOP":
        (shop.settings.data / "STOP").touch()
    elif change == "THREE":
        for n in range(3):
            shop.proposal(org, shop.p, fresh(shop, f"TK-X{n}"), f"PR-X{n}")
    elif change != "ROUTE":
        shop.run(change)
    reason = dev.ok("GET", "/problems/" + pb)["can_analyse"]
    assert reason["ok"] is False and word in reason["reason"]
    assert dev.no(409, "POST", f"/problems/{pb}/analyse") == {"detail": reason["reason"], "code": "blocked"}
    assert shop.one("SELECT count(*) FROM jobs") == 0


def test_closing_code_access_stops_running_work(shop):
    pb = fresh(shop)
    shop.dev.ok("POST", f"/problems/{pb}/analyse")
    shop.owner.ok("PATCH", "/projects/" + shop.p, {"code_access": "off"})
    assert shop.one("SELECT state FROM jobs") == "cancelled" and shop.one("SELECT status FROM problems WHERE id=?", pb) == "open"


def test_traceback_is_cleaned_or_refused(shop):
    path = f"/problems/{shop.pb}/traceback"
    refused = shop.dev.no(422, "POST", path, {"text": "Error\r\n\r\n\r\n\r\nDB_PASS\u200bWORD=hunter2xyz"})
    assert "baris 5" in refused["detail"] and "hunter2" not in refused["detail"] and refused["code"] == "secret"
    text = "TypeError: x\n  at pay (https://toko.example/assets/checkout.js?v=1&u=ani:1204:15)\n  user ani@toko.id"
    kept = shop.dev.ok("POST", path, {"text": text})["traceback"]
    assert "/assets/checkout.js" in kept and "1204:15" in kept and "toko.example" not in kept and "ani@" not in kept
    shop.dev.no(422, "POST", path, {"text": "x" * 20001})
    shop.dev.no(422, "POST", path, {"text": " \u200b"})


def test_release_and_verify(shop):
    pb = shop.pb
    assert shop.dev.no(409, "POST", f"/problems/{pb}/verify", {"note": "Sudah diuji di kasir"})["code"] == "state"
    assert shop.dev.no(409, "POST", f"/problems/{pb}/take")["code"] == "state"
    released = shop.dev.ok("POST", f"/problems/{pb}/release", {"version": "2.1"})
    assert released["released"]["version"] == "2.1" and released["released"]["by"] == "Budi"
    # Releasing something else makes the waiting proposal obsolete.
    assert released["proposal"] is None and released["history"][0]["state"] == "stale"
    shop.dev.no(409, "POST", f"/problems/{pb}/release")
    shop.dev.no(422, "POST", f"/problems/{pb}/verify", {"note": "ok"})
    assert shop.dev.ok("POST", f"/problems/{pb}/verify", {"note": "Sudah diuji di kasir"})["status"] == "verified"
    assert shop.it.ok("GET", "/tickets/TK-1")["status"] == "verified"
    other = fresh(shop)
    assert shop.dev.ok("POST", f"/problems/{other}/take")["status"] == "fixing"


def test_reopen_after_an_approval_that_failed(shop):
    path = f"/problems/{shop.pb}/reopen"
    assert shop.dev.no(409, "POST", path, {"reason": "Belum apa-apa", "from": "fixing"})["code"] == "state"
    shop.dev.ok("POST", "/proposals/PR-1/approve", shop.exact)
    shop.dev.no(422, "POST", path, {"reason": "x", "from": "fixing"})
    back = shop.dev.ok("POST", path, {"reason": "Uji otomatis gagal", "from": "fixing"})
    assert (back["status"], back["regressions"], back["proposal"], back["closed"]) == ("open", 0, None, None)
    assert back["history"][0]["state"] == "stale" and back["tickets"][0]["status"] == "code" and back["can_analyse"]["ok"]
    assert back["timeline"][-1]["text"] == "Dikembalikan ke daftar: Uji otomatis gagal" and back["timeline"][-1]["actor"] == "Budi"
    assert "Uji otomatis gagal" in shop.dev.ok("GET", "/proposals/PR-1")["decided"]["reason"]
    assert shop.dev.no(409, "GET", "/proposals/PR-1/patch")["code"] == "state"
    assert "Uji otomatis" not in str(shop.it.ok("GET", "/tickets/TK-1")["timeline"])
    assert tuple(shop.one("SELECT action,target FROM audit ORDER BY id DESC LIMIT 1")) == ("problem.reopen", shop.pb)
    # Work without a proposal must not show the patch that failed.
    assert shop.dev.ok("POST", f"/problems/{shop.pb}/take")["proposal"] is None


@pytest.mark.parametrize("verified", [False, True])
def test_staff_say_that_a_release_failed(shop, verified):
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    if verified:
        with shop.db.write() as db:
            flow.confirm(db, shop.now, db.execute("SELECT * FROM tickets").fetchone(), True)
    back = shop.dev.ok("POST", f"/problems/{shop.pb}/reopen", {"reason": "Rilis ditarik lagi", "from": "verified" if verified else "released"})
    assert (back["status"], back["regressions"], back["released"]) == ("open", 1, None)
    # A reporter who said yes is not contradicted.
    assert back["tickets"][0]["status"] == ("verified" if verified else "code")


def test_an_outdated_page_cannot_undo_a_release(shop):
    path = f"/problems/{shop.pb}/"
    shop.dev.ok("POST", "/proposals/PR-1/approve", shop.exact)
    shop.owner.ok("POST", path + "release", {"version": "2.1"})
    late = {"reason": "Belum sempat", "from": "fixing"}
    assert shop.dev.no(409, "POST", path + "reopen", late)["code"] == "state"
    shop.dev.no(422, "POST", path + "reopen", {"reason": "Belum sempat"})
    now = shop.dev.ok("GET", "/problems/" + shop.pb)
    assert (now["status"], now["regressions"], now["released"]["version"]) == ("released", 0, "2.1")
    # A yes in between is no reason to refuse "Masih bermasalah".
    confirmed(shop, "TK-1")
    assert shop.dev.ok("POST", path + "reopen", {"reason": "Gagal di toko lain", "from": "released"})["regressions"] == 1


def test_a_check_by_staff_that_proved_wrong_asks_the_reporter_again(shop):
    path = f"/problems/{shop.pb}/"
    shop.dev.ok("POST", path + "release")
    shop.dev.ok("POST", path + "verify", {"note": "Sudah diuji di kasir"})
    back = shop.dev.ok("POST", path + "reopen", {"reason": "Ternyata masih gagal", "from": "verified"})
    assert (back["status"], back["regressions"], back["tickets"][0]["status"]) == ("open", 1, "code")
    assert "belum menyelesaikan" in shop.it.ok("GET", "/tickets/TK-1")["timeline"][-1]["text"]
    assert shop.dev.ok("POST", path + "release")["tickets"][0]["status"] == "released"
    # A yes from the reporter counts again, also after an earlier check by staff.
    with shop.db.write() as db:
        flow.confirm(db, shop.now, db.execute("SELECT * FROM tickets").fetchone(), True)
    assert shop.dev.ok("POST", path + "reopen", {"reason": "Gagal di toko lain", "from": "verified"})["tickets"][0]["status"] == "verified"


def test_close_and_reopen_a_problem(shop):
    pb = fresh(shop)
    shop.ticket("A", shop.p, "TK-8")
    shop.ticket("A", shop.p, "TK-9")
    shop.run("UPDATE tickets SET problem_id=? WHERE id IN ('TK-8','TK-9')", pb)
    shop.it.ok("POST", "/tickets/TK-9/close", {"reason": "Laporan ganda"})
    shop.now += 5
    shop.dev.no(422, "POST", f"/problems/{pb}/close", {"reason": "x" * 301})
    assert shop.dev.no(409, "POST", f"/problems/{shop.pb}/close", {"reason": "Masih ada usulan"})["code"] == "state"
    shut = shop.dev.ok("POST", f"/problems/{pb}/close", {"reason": "Berasal dari ekstensi browser"})
    assert shut["status"] == "closed" and shut["closed"]["by"] == "Budi" and shut["closed"]["reason"] == "Berasal dari ekstensi browser"
    for key in ("TK-7", "TK-8"):
        ticket = shop.it.ok("GET", "/tickets/" + key)
        assert (ticket["status"], ticket["outcome_note"]) == ("closed", "Berasal dari ekstensi browser")
        assert ticket["timeline"][-1]["public"]
    for action, body in (("close", {"reason": "Sekali lagi"}), ("release", {}), ("take", {}), ("analyse", {})):
        shop.dev.no(409, "POST", f"/problems/{pb}/{action}", body)
    back = shop.dev.ok("POST", f"/problems/{pb}/reopen", {"reason": "Ternyata dari situs", "from": "closed"})
    assert (back["status"], back["regressions"], back["closed"]) == ("open", 0, None)
    # The reports that were closed with the problem return. The one that staff closed by itself does not.
    assert {t["id"]: t["status"] for t in back["tickets"]} == {"TK-7": "code", "TK-8": "code", "TK-9": "closed"}
    ticket = shop.it.ok("GET", "/tickets/TK-7")
    assert ticket["outcome_note"] is None and ticket["timeline"][-1]["text"] == "Laporan ini dibuka lagi."
    assert shop.it.ok("GET", "/tickets/TK-9")["outcome_note"] == "Laporan ganda"


def test_a_closed_problem_does_not_take_reports_back_by_itself(shop):
    """A reporter who said yes can still take it back after staff closed the problem."""
    shop.dev.ok("POST", f"/problems/{shop.pb}/release")
    row = lambda db: db.execute("SELECT * FROM tickets WHERE id='TK-1'").fetchone()
    with shop.db.write() as db:
        flow.confirm(db, shop.now, row(db), True)
    for action, seen in (("reopen", {"from": "verified"}), ("close", {})):
        shop.dev.ok("POST", f"/problems/{shop.pb}/{action}", {"reason": "Salah tekan"} | seen)
    with shop.db.write() as db:
        flow.confirm(db, shop.now, row(db), False)
    assert shop.it.ok("GET", "/tickets/TK-1")["status"] == "it"
    assert shop.dev.ok("GET", "/problems/" + shop.pb)["status"] == "closed"


def test_own_decisions_leave_read_tickets_read(shop):
    shop.ticket("A", shop.p, "TK-2")
    shop.dev.ok("POST", "/tickets/TK-2/link", {"problem_id": shop.pb})
    shop.ticket("A", shop.p, "TK-3")
    shop.dev.ok("POST", "/tickets/TK-3/link", {"problem_id": shop.pb})
    shop.dev.ok("GET", "/tickets/TK-1")
    shop.run("UPDATE tickets SET updated=? WHERE id='TK-3'", shop.now + 1)
    unread = lambda person: [t["id"] for t in person.ok("GET", "/tickets")["items"] if t["unread"]]
    assert unread(shop.dev) == ["TK-3"]
    path = f"/problems/{shop.pb}/"
    for url, body in (("/proposals/PR-1/approve", shop.exact), (path + "release", {}), (path + "reopen", {"reason": "Gagal", "from": "released"}),
                      (path + "take", {}), (path + "release", {}), (path + "verify", {"note": "Sudah diuji di kasir"})):
        shop.now += 5
        shop.dev.ok("POST", url, body)
        assert unread(shop.dev) == ["TK-3"] and len(unread(shop.it)) == 3, url


def test_handoff_view(shop):
    shop.run("UPDATE problems SET handoff=? WHERE id=?", pack({"summary": "Bukan di kode", "at": 0}), shop.pb)
    handoff = shop.dev.ok("GET", "/problems/" + shop.pb)["handoff"]
    assert handoff == {"summary": "Bukan di kode", "checked": [], "files_read": [], "citations": [],
                       "at": "1970-01-01T00:00:00.000Z"}


# Proposals

def test_approval_then_patch(shop, tmp_path):
    path = "/proposals/PR-1"
    assert shop.dev.no(409, "GET", path + "/patch")["code"] == "state"
    late = shop.sign_in("A", "Budi", reauth=0)
    assert late.no(403, "POST", path + "/approve", shop.exact)["code"] == "reauth"
    done = shop.dev.ok("POST", path + "/approve", shop.exact)
    assert done["state"] == "approved" and done["decided"]["by"] == "Budi" and shop.asked == [(shop.p, ["src/checkout.js"])]
    detail = shop.dev.ok("GET", "/problems/" + shop.pb)
    assert detail["status"] == "fixing" and detail["proposal"]["id"] == "PR-1" and detail["tickets"][0]["status"] == "fixing"
    assert shop.dev.no(409, "POST", path + "/approve", shop.exact)["code"] == "state"
    assert shop.dev.no(409, "POST", path + "/reject", {"reason": "Batal"})["code"] == "state"
    response = shop.dev.call("GET", path + "/patch")
    assert response.headers["content-type"].startswith("text/x-diff") and "PR-1.patch" in response.headers["content-disposition"]
    head = response.text[:response.text.index("--- a/")]
    assert all(part in head for part in ("PR-1", shop.pb, "c0ffee", "Budi"))
    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    (work / "src/checkout.js").write_bytes(b"const a = 1\nconst total = cart.sum\nconst b = 2\n")
    done = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-"], cwd=work, input=response.content, capture_output=True)
    assert done.returncode == 0, done.stderr
    assert (work / "src/checkout.js").read_bytes() == b"const a = 1\nconst total = cart.total\nconst b = 2\n"
    assert shop.one("SELECT count(*) FROM audit WHERE action LIKE 'proposal.%'") == 2


@pytest.mark.parametrize("blobs", [{"src/checkout.js": "blob2"}, {}])
def test_changed_repository_makes_the_proposal_stale(shop, blobs):
    shop.blobs = blobs
    assert shop.dev.no(409, "POST", "/proposals/PR-1/approve", shop.exact)["code"] == "stale"
    assert shop.dev.ok("GET", "/proposals/PR-1")["state"] == "stale"
    detail = shop.dev.ok("GET", "/problems/" + shop.pb)
    assert detail["status"] == "open" and detail["proposal"] is None and detail["can_analyse"]["ok"]
    assert shop.dev.no(409, "POST", "/proposals/PR-1/approve", shop.exact)["code"] == "stale"
    shop.dev.no(409, "GET", "/proposals/PR-1/patch")


def test_approval_binds_the_exact_bytes(shop):
    for wrong in ({"diff_hash": "x"}, {"base_commit": "other"}):
        assert shop.dev.no(409, "POST", "/proposals/PR-1/approve", shop.exact | wrong)["code"] == "stale"
    assert shop.asked == [] and shop.dev.ok("GET", "/proposals/PR-1")["state"] == "ready"
    shop.broken = True
    answer = shop.dev.no(502, "POST", "/proposals/PR-1/approve", shop.exact)
    assert answer["code"] == "repo" and "token" not in str(answer)
    shop.broken = False
    (shop.settings.data / "STOP").touch()
    assert shop.dev.no(409, "POST", "/proposals/PR-1/approve", shop.exact)["code"] == "code_access"
    assert shop.dev.ok("GET", "/proposals/PR-1")["state"] == "ready"


@pytest.mark.parametrize("meanwhile,code,state", [
    (lambda s: s.owner.ok("POST", "/proposals/PR-1/reject", {"reason": "Jangan"}), "state", "rejected"),
    (lambda s: s.owner.ok("POST", f"/problems/{s.pb}/release"), "stale", "stale"),
    (lambda s: s.run("UPDATE memberships SET role='it' WHERE user_id='US-Budi'"), "changed", "ready"),
    (lambda s: s.owner.ok("PATCH", "/projects/" + s.p, {"code_access": "off"}), "code_access", "ready")])
def test_state_is_checked_again_after_reading_the_repository(shop, meanwhile, code, state):
    shop.meanwhile = lambda: meanwhile(shop)
    assert shop.dev.no(409, "POST", "/proposals/PR-1/approve", shop.exact)["code"] == code
    assert shop.owner.ok("GET", "/proposals/PR-1")["state"] == state


def test_rejection_reopens_the_problem(shop):
    shop.dev.no(422, "POST", "/proposals/PR-1/reject", {"reason": "x"})
    row = shop.dev.ok("POST", "/proposals/PR-1/reject", {"reason": "Bukan penyebabnya"})
    assert row["decided"]["reason"] == "Bukan penyebabnya"
    assert shop.dev.ok("GET", "/problems/" + shop.pb)["status"] == "open"
    assert "Bukan penyebabnya" not in shop.one("SELECT group_concat(detail) FROM audit")


def test_activity_pages(shop):
    for number in range(60):
        shop.run("INSERT INTO audit(org_id,actor,action,target,created) VALUES('A','Ani','x',?,1)", str(number))
    first = shop.owner.ok("GET", "/activity")
    second = shop.owner.ok("GET", "/activity?before=" + first["next"])
    assert [a["target"] for a in first["items"] + second["items"]] == [str(n) for n in range(59, -1, -1)]
    shop.owner.no(422, "GET", "/activity?before=-1")


def test_two_people_decide_at_once(shop):
    """Exactly one decision wins."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        both = [pool.submit(shop.dev.call, "POST", "/proposals/PR-1/approve", shop.exact),
                pool.submit(shop.owner.call, "POST", "/proposals/PR-1/reject", {"reason": "Jangan"})]
        codes = sorted(job.result().status_code for job in both)
    assert codes == [200, 409]


def test_proposals_that_wait_for_a_decision(shop):
    (waiting,) = shop.owner.ok("GET", "/proposals")
    assert set(waiting) == {"id", "problem_id", "title", "summary", "project", "created_at"}
    assert waiting["id"] == "PR-1" and waiting["project"]["id"] == shop.p
    shop.it.no(403, "GET", "/proposals")
    other = shop.project("A", shop.owner, "Gudang")
    shop.owner.ok("PATCH", "/team/US-Budi", {"projects": [other]})
    assert shop.sign_in("A", "Budi").ok("GET", "/proposals") == []
    shop.org("B")
    assert shop.user("B", "Luar", "owner").ok("GET", "/proposals") == []
    shop.owner.ok("POST", "/proposals/PR-1/reject", {"reason": "Belum tepat"})
    assert shop.owner.ok("GET", "/proposals") == []


def test_installation_tests_are_not_counted_as_work(shop):
    count = lambda: {k: v for k, v in shop.owner.ok("GET", "/projects/" + shop.p).items() if k in ("open", "unread")}
    before = count()
    shop.ticket("A", shop.p, "TK-UJI", status="received", test=1)
    assert count() == before and before["open"] == 1
    shop.ticket("A", shop.p, "TK-ASLI", status="received")
    assert count() == {"open": before["open"] + 1, "unread": before["unread"] + 1}


# Random work

class Guess:
    """A model that answers anything the schema allows."""
    def __init__(self, rng):
        self.rng = rng

    def triage(self):
        return None

    def run(self, route, *, data, **_):
        outcome = self.rng.choice(["explain", "code", "it", "question", "down"])
        if outcome == "down":
            raise ModelError("unavailable")
        return SimpleNamespace(processor="Uji", value=triage.Triage(
            outcome=outcome, note=data["notes"][0]["id"], question="where", title="Tombol macet", reason="Tebakan.",
            same_as=None))


@pytest.mark.parametrize("seed", [1, 3, 122])
def test_random_work_keeps_every_report_in_sight(shop, seed):
    """Staff, reporters and the clock act in any order. Refusals are fine. A report that nobody can find is not."""
    rng = random.Random(seed)
    ctx, key = replace(shop.ctx, models=Guess(rng)), shop.settings.signing_key()
    site = shop.one("SELECT site_key FROM projects")
    note = shop.it.ok("POST", f"/projects/{shop.p}/notes", {"title": "Bayar", "body": "Coba muat ulang."})["id"]
    dev = shop.sign_in("A", "Budi", reauth=1e9)
    shop.run("UPDATE sessions SET expires=9e12")
    shop.run("UPDATE projects SET ticket_cap=5000")
    receipts, owed = {}, set()
    # Ids differ on every run, so a repeatable choice needs rows in the order they were made.
    some = lambda sql: rng.choice(every(sql))

    def every(sql, *values):
        with shop.db.read() as db:
            return [dict(row) for row in db.execute(sql, values)]

    def report():
        requests = [{"method": "POST", "path": path, "status": 500, "at": "2026-12-23T00:00:00Z"} for path in rng.choice([["/a"], ["/b"], []])]
        body = reports.Report.model_validate({
            "token": sign_frame(key, site, "https://toko.example", shop.now), "nonce": f"{rng.getrandbits(80):024}",
            "message": "Tombol bayar macet", "signals": {"page": "/bayar", "requests": requests}, "test": rng.random() < .1})
        made = reports.submit(ctx, key, site, body, "10.0.0.1")
        if not body.test:   # The page of an installation test has no way to write back.
            receipts[made["ticket"]["id"]] = made["receipt"]

    def reporter():
        if not receipts:
            return
        ticket, receipt = rng.choice(list(receipts.items()))
        name, act = rng.choice([("reply", reports.reply("Masih macet")), ("reply", reports.reply("Halo?")), ("yes", reports.confirm(True, None)),
                                ("no", reports.confirm(False, None)), ("answer", reports.answer("Di keranjang"))])
        reports.change(ctx, receipt, "10.0.0.1", act)
        if name in ("no", "answer"):    # Both send the report on by themselves.
            owed.discard(ticket)
        elif name == "reply":
            owed.add(ticket)

    def on_ticket():
        ticket, other = some("SELECT id FROM tickets ORDER BY rowid")["id"], some("SELECT id FROM problems ORDER BY rowid")["id"]
        action, body = rng.choice([
            ("reply", {"body": "Sedang dicek"}), ("note", {"body": "Kasir 2"}), ("route", {"to": "it"}), ("route", {"to": "code"}),
            ("route", {"to": "explained", "note_id": note}), ("route", {"to": "explained", "body": "Sudah normal"}),
            ("close", {"reason": "Laporan ganda"}), ("link", {"problem_id": other})])
        if press(f"/tickets/{ticket}/{action}", body) and action != "note":
            owed.discard(ticket)

    def on_problem():
        row = some("SELECT id,status FROM problems ORDER BY rowid")
        if row["status"] == "open" and rng.random() < .3 and not every("SELECT 1 FROM proposals WHERE state='ready' AND problem_id=?", row["id"]):
            return shop.proposal("A", shop.p, row["id"], f"PR-{rng.getrandbits(40)}")
        linked = {t["id"] for t in every("SELECT id FROM tickets WHERE problem_id=?", row["id"])}
        action, body = rng.choice([("take", {}), ("release", {}), ("verify", {"note": "Sudah diuji di kasir"}),
                                   ("reopen", {"reason": "Masih gagal", "from": row["status"]}), ("close", {"reason": "Bukan kerusakan"})])
        if press(f"/problems/{row['id']}/{action}", body) and action in ("release", "close"):
            owed.difference_update(linked)

    def on_proposal():
        row = some("SELECT id,diff_hash,base_commit FROM proposals ORDER BY rowid")
        if rng.random() < .5:
            press(f"/proposals/{row['id']}/reject", {"reason": "Bukan ini"})
        else:
            press(f"/proposals/{row['id']}/approve", {k: row[k] for k in ("diff_hash", "base_commit")})

    def press(path, body):
        status = dev.call("POST", path, body).status_code
        assert status in (200, 409) or status == 422 and body.get("from") in ("open", "analysing", "proposed"), (path, body, status)
        return status == 200

    def clock():
        shop.now += rng.choice([3700, 90000, 8 * 86400])
        with shop.db.write() as db:
            flow.expire(db, shop.now)
            triage.unanswered(db, shop.now)

    def worker():
        jobs.work(shop.db, "triage", lambda: shop.now, lambda job: triage.handle(ctx, job), triage.failed)

    def pages(status):
        found, before = [], ""
        while before is not None:
            page = shop.it.ok("GET", f"/tickets?status={status}&before={before}")
            found, before = found + page["items"], page["next"]
        return found

    for step in range(150):
        shop.now += 1
        act = rng.choices([report, worker, reporter, on_ticket, on_problem, on_proposal, clock], [4, 5, 6, 5, 5, 2, 1])[0]
        try:
            act()
        except Refused as refused:
            assert refused.status_code in (409, 429)
        here = (seed, step, act.__name__)
        rows = every("SELECT t.id,t.status,b.status AS problem FROM tickets t LEFT JOIN problems b ON b.id=t.problem_id")
        for row in rows:
            if row["status"] in ("released", "unconfirmed"):
                assert row["problem"] in ("released", "verified"), (here, row)
            if row["status"] in ("code", "fixing"):
                assert row["problem"] in flow.WORKING, (here, row)
            if row["status"] == "verified" and row["problem"] in flow.WORKING:
                last = every("SELECT kind FROM events WHERE ticket_id=? AND kind IN ('confirmed','verified') ORDER BY id DESC", row["id"])
                assert last[0]["kind"] == "confirmed", (here, row)
        if step % 5:
            continue
        shown = {status: pages(status) for status in ("todo", "waiting", "done")}
        assert sorted(t["id"] for part in shown.values() for t in part) == sorted(row["id"] for row in rows), here
        counts = shop.it.ok("GET", "/projects/" + shop.p)
        assert counts["open"] == sum(not t["test"] for t in shown["todo"] + shown["waiting"]), here
        assert counts["unread"] == sum(t["unread"] and not t["test"] for part in shown.values() for t in part), here
        # A question or an unread report reaches a person within a day by itself.
        soon = {t["id"] for t in shown["waiting"] if t["status"] in ("received", "question")}
        assert owed <= {t["id"] for t in shown["todo"]} | soon, (here, owed)
        # A fault that came back after a confirmation stays in sight through its reports.
        sight = {t["problem_id"] for t in shown["todo"] + shown["waiting"]}
        lost = {t["problem_id"] for t in shown["done"] if t["status"] == "verified" and t["problem_status"] in flow.WORKING} - sight
        assert not lost, (here, lost)
    assert len(receipts) > 10
