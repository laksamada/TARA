import threading
import time

import pytest

from tara.core.web import digest

from .test_hub_helpers import HUB, PASSWORD, Person, World, shop, world  # noqa: F401

NEW = {"email": "Ani@Contoh.id", "password": "rahasia panjang", "name": " Ani  S ", "org": "Toko Ani"}


def signed(person, response):
    assert response.status_code == 200, response.text
    person.headers["X-CSRF-Token"] = response.json()["csrf"]
    return response.json()


def test_first_signup_creates_everything_once(world):
    guest = world.guest()
    assert guest.ok("GET", "/session") == {"user": None, "signup": True, "kit": False}
    response = guest.call("POST", "/signup", NEW)
    session = signed(guest, response)
    cookie = response.headers["set-cookie"]
    assert all(part in cookie for part in ("HttpOnly", "SameSite=lax", "Path=/api")) and "Secure" not in cookie
    assert session["user"]["email"] == "ani@contoh.id" and session["user"]["name"] == "Ani S" and session["role"] == "owner"
    assert session["reauth_until"] and session["models"] == {"triage": "off", "cloud": "scripted", "local": True, "stopped": False}
    assert session["local_repos"] is False
    [sample] = guest.ok("GET", "/projects")
    assert sample["sample"] and sample["unread"] == sample["open"] == 0 and sample["status"] == "waiting"
    [ticket] = guest.ok("GET", "/tickets")["items"]
    detail = guest.ok("GET", "/tickets/" + ticket["id"])
    assert detail["status"] == "explained" and detail["test"] and detail["outcome_note"]
    # A released or verified problem here would serve the repaired shop script.
    assert world.one("SELECT count(*) FROM problems") == 0
    value = guest.cookies["tara_hub"]
    assert world.one("SELECT digest FROM sessions") == digest(value) and value.encode() not in world.settings.database.read_bytes()
    other = world.guest()
    assert other.ok("GET", "/session")["signup"] is False
    assert other.no(403, "POST", "/signup", {**NEW, "email": "b@contoh.id"})["code"] == "closed"


def test_two_first_signups_leave_one_owner(world):
    results, start = [], threading.Barrier(2)

    def go(email):
        guest = world.guest()
        start.wait()
        results.append(guest.call("POST", "/signup", {**NEW, "email": email}).status_code)
    threads = [threading.Thread(target=go, args=(f"{n}@contoh.id",)) for n in "ab"]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == [200, 403]
    assert [world.one(f"SELECT count(*) FROM {t}") for t in ("users", "orgs", "projects", "memberships")] == [1] * 4


def test_signup_failure_leaves_nothing(world, monkeypatch):
    monkeypatch.setattr("tara.hub.samples.create", lambda *a: 1 / 0)
    assert world.guest().no(500, "POST", "/signup", NEW)["detail"].startswith("Ada gangguan")
    assert world.one("SELECT count(*) FROM users") == world.one("SELECT count(*) FROM orgs") == 0


def test_open_signup_and_secure_cookie(tmp_path):
    world = World(tmp_path, open_signup=True, cloud_route="off", hub_origin="https://hub.example",
                  intake_origin="https://lapor.example")
    person = Person(world)
    person.base_url, person.headers["Origin"] = "https://hub.example", "https://hub.example"
    response = person.call("POST", "/signup", NEW)
    assert "Secure" in response.headers["set-cookie"] and not response.json()["models"]["local"]
    again = Person(world)
    again.base_url, again.headers["Origin"] = "https://hub.example", "https://hub.example"
    assert again.no(409, "POST", "/signup", NEW)["code"] == "exists"
    assert again.call("POST", "/signup", {**NEW, "email": "z@contoh.id"}).status_code == 200


@pytest.mark.parametrize("change,word", [
    ({"password": "pendek"}, "10 sampai 128"), ({"password": "x" * 129}, "10 sampai 128"), ({"email": "bukan"}, "email"),
    ({"name": "\u200b"}, "Nama"), ({"org": "x"}, "Nama organisasi"), ({"extra": 1}, "belum sesuai"), ({"name": 5}, "Nama")])
def test_bad_signup_gets_a_plain_sentence(world, change, word):
    answer = world.guest().no(422, "POST", "/signup", NEW | change)
    assert word in answer["detail"] and isinstance(answer["detail"], str)


def test_broken_requests_are_refused_plainly(world):
    guest = world.guest()
    for content, status in (("{", 422), ('{"email":"\\ud800@a.id","password":"x"}', 422), ("[]", 422), ("[" * 200_000, 422), ("x" * 300_000, 413)):
        response = guest.post("/api/login", content=content)
        assert response.status_code == status and isinstance(response.json()["detail"], str)
    assert guest.post("/api/login", content="{}", headers={"Content-Type": "text/plain"}).status_code == 415
    assert guest.post("/api/login", json={}, headers={"Origin": "http://127.0.0.1:8080"}).status_code == 403
    assert guest.post("/api/login", json={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    del guest.headers["Origin"]
    assert guest.post("/api/login", json={}).status_code == 403


def test_login_limits_and_equal_refusal(shop):
    guest = shop.guest()
    wrong = guest.no(401, "POST", "/login", {"email": "ani@contoh.id", "password": "salah salah"})
    assert wrong == guest.no(401, "POST", "/login", {"email": "tidak@ada.id", "password": "salah salah"})
    session = signed(guest, guest.call("POST", "/login", {"email": " ANI@contoh.id ", "password": PASSWORD}))
    assert session["user"]["name"] == "Ani" and session["reauth_until"]
    shop.run("UPDATE limits SET hits=10 WHERE digest=?",
             digest("login-email|" + digest("ani@contoh.id") + "|testclient"))
    blocked = guest.call("POST", "/login", {"email": "ani@contoh.id", "password": PASSWORD})
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    # Another account from the same address still works until the address limit.
    shop.run("UPDATE limits SET hits=50 WHERE digest=?", digest("login-address|testclient"))
    assert guest.no(429, "POST", "/login", {"email": "budi@contoh.id", "password": PASSWORD})["code"] == "limit"
    shop.now += 901
    assert guest.call("POST", "/login", {"email": "ani@contoh.id", "password": PASSWORD}).status_code == 200


def test_a_stranger_cannot_lock_an_owner_out(tmp_path):
    world = World(tmp_path, client_ip_header="X-Real-IP")
    world.user(world.org("A"), "Ani", "owner")

    def login(address, password):
        guest = world.guest()
        guest.headers["X-Real-IP"] = address
        return guest.call("POST", "/login", {"email": "ani@contoh.id", "password": password}).status_code
    # One stranger is still held to ten tries, also with many addresses from one IPv6 network.
    assert [login(f"2001:db8:1:2::{n}", "salah salah") for n in range(1, 12)] == [401] * 10 + [429]
    assert login("198.51.100.7", PASSWORD) == login("2001:db8:1:3::1", PASSWORD) == 200


def test_a_login_flood_leaves_threads_for_everyone_else(shop):
    from tara.hub import accounts
    results = []
    login = lambda n: results.append(shop.guest().call("POST", "/login", {"email": f"{n}@ada.id", "password": PASSWORD}))
    threads = [threading.Thread(target=login, args=(n,)) for n in range(12)]
    # Both hashing slots are busy, so every accepted login has to wait.
    with accounts.HASHING, accounts.HASHING:
        [t.start() for t in threads]
        for _ in range(200):
            if len(results) == 4:
                break
            time.sleep(.05)
        assert [r.status_code for r in results] == [503] * 4
        assert results[0].json()["code"] == "busy" and results[0].headers["retry-after"]
    [t.join() for t in threads]
    assert sorted(r.status_code for r in results) == [401] * 8 + [503] * 4
    shop.guest().ok("POST", "/login", {"email": "ani@contoh.id", "password": PASSWORD})


def test_unknown_email_does_the_same_work(shop, monkeypatch):
    calls = []
    from tara.hub import accounts
    real = accounts.scramble
    monkeypatch.setattr(accounts, "scramble", lambda *a: calls.append(1) or real(*a))
    for email in ("ani@contoh.id", "tidak@ada.id"):
        shop.guest().no(401, "POST", "/login", {"email": email, "password": "salah salah"})
    assert len(calls) == 2


def test_session_needs_csrf_and_expires(shop):
    good = shop.dev.headers.pop("X-CSRF-Token")
    assert shop.dev.no(403, "POST", "/tickets/TK-1/note", {"body": "x"})["code"] == "csrf"
    odd = shop.dev.post("/api/tickets/TK-1/note", json={"body": "x"}, headers=[(b"X-CSRF-Token", b"\xff")])
    assert odd.json()["code"] == "csrf"
    shop.dev.headers["X-CSRF-Token"] = good
    shop.now += 14 * 86400 + 1
    assert shop.dev.no(401, "GET", "/projects")["code"] == "session"


def test_logout_ends_the_session_on_the_server(shop):
    value = shop.dev.cookies["tara_hub"]
    shop.dev.ok("POST", "/logout")
    shop.dev.cookies.set("tara_hub", value, domain="localhost.local", path="/api")
    shop.dev.no(401, "GET", "/projects")


def test_reauth_lasts_fifteen_minutes(shop):
    late = shop.sign_in("A", "Ani", reauth=0)
    key = f"/projects/{shop.p}/key"
    assert late.no(403, "POST", key, {"action": "disable"})["code"] == "reauth"
    assert late.no(403, "POST", "/reauth", {"password": "salah salah"})["code"] == "password"
    assert late.ok("POST", "/reauth", {"password": PASSWORD})["until"]
    assert late.ok("POST", key, {"action": "disable"})["status"] == "disabled"
    shop.now += 901
    assert late.no(403, "POST", key, {"action": "enable"})["code"] == "reauth"


def test_password_change_ends_other_sessions(shop):
    other = shop.sign_in("A", "Budi")
    shop.dev.no(403, "POST", "/password", {"current": "salah salah", "password": "kata sandi baru"})
    shop.dev.ok("POST", "/password", {"current": PASSWORD, "password": "kata sandi baru"})
    shop.dev.ok("GET", "/projects")
    other.no(401, "GET", "/projects")
    shop.guest().no(401, "POST", "/login", {"email": "budi@contoh.id", "password": PASSWORD})
    shop.guest().ok("POST", "/login", {"email": "budi@contoh.id", "password": "kata sandi baru"})


def test_switching_organisation(shop):
    shop.org("B")
    shop.run("INSERT INTO memberships VALUES('B','US-Budi','it',NULL,9e9)")
    shop.org("C")
    assert shop.dev.no(404, "POST", "/org", {"org_id": "C"})["code"] == "missing"
    session = shop.dev.ok("POST", "/org", {"org_id": "B"})
    assert session["role"] == "it" and len(session["orgs"]) == 2
    assert shop.dev.ok("GET", "/projects") == []
    shop.dev.no(404, "GET", "/tickets/TK-1")


def test_an_old_tab_cannot_write_after_a_switch(shop):
    """Tabs share one cookie. The tab that still shows organisation A must not change organisation B."""
    shop.org("B")
    shop.run("INSERT INTO memberships VALUES('B','US-Ani','owner',NULL,9e9)")
    shop.run("INSERT INTO memberships VALUES('B','US-Budi','it',NULL,9e9)")
    old = shop.owner.headers["X-CSRF-Token"]
    fresh = signed(shop.owner, shop.owner.call("POST", "/org", {"org_id": "B"}))["csrf"]
    shop.owner.headers["X-CSRF-Token"] = old
    assert shop.owner.no(403, "DELETE", "/team/US-Budi")["code"] == "csrf"
    assert shop.owner.no(403, "POST", "/projects", {"name": "Toko", "origin": "https://lain.example"})["code"] == "csrf"
    assert shop.one("SELECT count(*) FROM memberships WHERE user_id='US-Budi'") == 2
    shop.owner.headers["X-CSRF-Token"] = fresh
    shop.owner.ok("DELETE", "/team/US-Budi")
    assert shop.one("SELECT org_id FROM memberships WHERE user_id='US-Budi'") == "A"


def test_invitation_is_single_use_and_scoped(shop):
    made = shop.owner.ok("POST", "/team/invites", {"role": "it", "projects": [shop.p]})
    assert made["url"] == f"{HUB}/#/undangan/{made['code']}"
    guest, path = shop.guest(), "/invites/" + made["code"]
    assert guest.ok("GET", path)["role"] == "it"
    guest.no(401, "POST", path + "/accept")
    guest.no(422, "POST", path + "/accept", {"email": "dodi@contoh.id", "password": "panjang sekali"})
    session = signed(guest, guest.call("POST", path + "/accept",
                                       {"email": "dodi@contoh.id", "password": "panjang sekali", "name": "Dodi"}))
    assert session["role"] == "it"
    assert shop.guest().no(404, "GET", path)["code"] == "link"
    shop.guest().no(404, "POST", path + "/accept", {"email": "e@contoh.id", "password": "panjang sekali", "name": "E"})
    late = shop.owner.ok("POST", "/team/invites", {"role": "it", "projects": None})
    shop.now += 72 * 3600 + 1
    shop.guest().no(404, "GET", "/invites/" + late["code"])
    shop.guest().no(404, "GET", "/invites/" + "x" * 5000)
    everything = shop.one("SELECT group_concat(detail||target) FROM audit")
    assert made["code"] not in everything and late["code"] not in everything


def test_existing_account_joins_with_its_own_password(shop):
    org = shop.org("B")
    boss = shop.user(org, "Eka", "owner")
    code = boss.ok("POST", "/team/invites", {"role": "developer", "projects": None})["code"]
    path = f"/invites/{code}/accept"
    shop.guest().no(401, "POST", path, {"email": "budi@contoh.id", "password": "tebak tebakan", "name": "Palsu"})
    assert shop.guest().ok("POST", path, {"email": "budi@contoh.id", "password": PASSWORD, "name": "x"})["org"]["id"] == "B"
    assert shop.one("SELECT name FROM users WHERE id='US-Budi'") == "Budi"
    second = boss.ok("POST", "/team/invites", {"role": "it", "projects": None})["code"]
    old = shop.it.headers["X-CSRF-Token"]
    assert signed(shop.it, shop.it.call("POST", f"/invites/{second}/accept"))["org"]["id"] == "B"
    assert shop.it.headers["X-CSRF-Token"] != old
    third = boss.ok("POST", "/team/invites", {"role": "owner", "projects": None})["code"]
    # Already a member: the invitation is refused and stays usable.
    assert shop.it.no(409, "POST", f"/invites/{third}/accept")["code"] == "member"
    shop.guest().ok("GET", "/invites/" + third)


def test_a_removed_member_can_come_back_with_a_new_password(shop):
    shop.owner.ok("DELETE", "/team/US-Budi")
    code = shop.owner.ok("POST", "/team/invites", {"role": "it", "projects": None})["code"]
    path, body = f"/invites/{code}/accept", {"email": "budi@contoh.id", "password": "kata sandi baru"}
    assert shop.guest().no(422, "POST", path, body)["detail"] == "Nama wajib diisi."
    session = shop.guest().ok("POST", path, body | {"name": "Budi Baru"})
    assert session["user"] == {"id": "US-Budi", "name": "Budi Baru", "email": "budi@contoh.id"} and session["role"] == "it"
    shop.guest().ok("POST", "/login", body)
    # An account that is still a member anywhere keeps its password.
    again = shop.owner.ok("POST", "/team/invites", {"role": "it", "projects": None})["code"]
    shop.guest().no(401, "POST", f"/invites/{again}/accept", {"email": "citra@contoh.id", "password": "kata sandi baru", "name": "X"})
    assert shop.one("SELECT name FROM users WHERE id='US-Citra'") == "Citra"


def test_reset_link(shop):
    made = shop.owner.ok("POST", "/team/US-Budi/reset")
    code = made["url"].split("/#/sandi/")[1]
    session = shop.guest().ok("POST", "/resets/" + code, {"password": "kata sandi baru"})
    assert session["user"]["id"] == "US-Budi"
    shop.dev.no(401, "GET", "/projects")
    shop.guest().no(404, "POST", "/resets/" + code, {"password": "kata sandi baru"})
    assert shop.owner.no(409, "POST", "/team/US-Ani/reset")["code"] == "self"
    # A person who joined elsewhere since the link was made is not at the mercy of one owner.
    code = shop.owner.ok("POST", "/team/US-Citra/reset")["url"].split("/#/sandi/")[1]
    shop.org("B")
    shop.run("INSERT INTO memberships VALUES('B','US-Citra','it',NULL,1)")
    shop.guest().no(409, "POST", "/resets/" + code, {"password": "kata sandi baru"})
    assert shop.owner.no(409, "POST", "/team/US-Citra/reset")["code"] == "other_org"
