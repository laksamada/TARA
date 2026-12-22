"""Walk every registered route. A new route fails here until its access rule is written down."""
import re

import pytest

from .test_hub_helpers import SECRET, shop, world  # noqa: F401

ANYONE, MEMBER, CODER, OWNER = "anyone", "member", "coder", "owner"
P, T, B, R = "/projects/{project_id}", "/tickets/{ticket_id}", "/problems/{problem_id}", "/proposals/{proposal_id}"
RULES = {
    ("GET", "/session"): (ANYONE, None), ("POST", "/signup"): (ANYONE, None), ("POST", "/login"): (ANYONE, None),
    ("GET", "/invites/{code}"): (ANYONE, None), ("POST", "/invites/{code}/accept"): (ANYONE, None),
    ("POST", "/resets/{code}"): (ANYONE, None),
    ("POST", "/logout"): (MEMBER, {}), ("POST", "/reauth"): (MEMBER, {"password": "x"}),
    ("POST", "/password"): (MEMBER, {"current": "x", "password": "0123456789"}), ("POST", "/org"): (MEMBER, {"org_id": "A"}),
    ("GET", "/team"): (MEMBER, None), ("POST", "/team/invites"): (OWNER, {"role": "it", "projects": ["{project}"]}),
    ("DELETE", "/team/invites/{invite_id}"): (OWNER, {}), ("PATCH", "/team/{user_id}"): (OWNER, {"role": "it"}),
    ("DELETE", "/team/{user_id}"): (OWNER, {}), ("POST", "/team/{user_id}/reset"): (OWNER, {}),
    ("GET", "/projects"): (MEMBER, None), ("POST", "/projects"): (OWNER, {"name": "Baru", "origin": "https://a.id"}),
    ("GET", P): (MEMBER, None), ("PATCH", P): (OWNER, {"name": "Baru"}), ("DELETE", P): (OWNER, {"confirm": "Toko Ani"}),
    ("POST", P + "/origins"): (OWNER, {"origin": "https://b.id"}),
    ("DELETE", P + "/origins"): (OWNER, {"origin": "https://toko.example"}),
    ("POST", P + "/key"): (OWNER, {"action": "rotate"}), ("POST", P + "/identity"): (OWNER, {"action": "rotate"}),
    ("POST", P + "/check"): (CODER, {}), ("GET", P + "/install"): (MEMBER, None), ("GET", P + "/notes"): (MEMBER, None),
    ("POST", P + "/notes"): (MEMBER, {"title": "Judul", "body": "Isinya"}),
    ("PATCH", P + "/notes/{note_id}"): (MEMBER, {"title": "Judul"}), ("DELETE", P + "/notes/{note_id}"): (MEMBER, {}),
    ("POST", P + "/alert"): (OWNER, {"url": None}), ("POST", P + "/alert/test"): (OWNER, {}),
    ("POST", P + "/repo/local"): (OWNER, {"path": "x", "branch": "main"}), ("POST", P + "/repo/github"): (OWNER, {}),
    ("GET", P + "/repo/choices"): (OWNER, None), ("POST", P + "/repo/select"): (OWNER, {"repo_id": 1, "branch": "main"}),
    ("DELETE", P + "/repo"): (OWNER, {}), ("GET", "/github/callback"): (OWNER, None),
    ("GET", "/tickets"): (MEMBER, None), ("GET", T): (MEMBER, None), ("POST", T + "/reply"): (MEMBER, {"body": "Halo"}),
    ("POST", T + "/note"): (MEMBER, {"body": "Halo"}), ("POST", T + "/route"): (MEMBER, {"to": "it"}),
    ("POST", T + "/close"): (MEMBER, {"reason": "Selesai"}), ("POST", T + "/link"): (CODER, {"problem_id": "{problem}"}),
    ("GET", B): (CODER, None), ("POST", B + "/traceback"): (CODER, {"text": "Error"}), ("POST", B + "/analyse"): (CODER, {}),
    ("POST", B + "/take"): (CODER, {}), ("POST", B + "/release"): (CODER, {}),
    ("POST", B + "/reopen"): (CODER, {"reason": "Uji gagal", "from": "fixing"}), ("POST", B + "/close"): (CODER, {"reason": "Bukan kerusakan"}),
    ("POST", B + "/verify"): (CODER, {"note": "Sudah diuji di produksi"}), ("POST", "/jobs/{job_id}/cancel"): (CODER, {}),
    ("GET", "/proposals"): (CODER, None), ("GET", R): (CODER, None), ("POST", R + "/approve"): (CODER, {"diff_hash": "{hash}", "base_commit": "c0ffee"}),
    ("POST", R + "/reject"): (CODER, {"reason": "Salah"}), ("GET", R + "/patch"): (CODER, None),
    ("GET", "/activity"): (OWNER, None),
}
RANK = {MEMBER: {"owner", "developer", "it"}, CODER: {"owner", "developer"}, OWNER: {"owner"}}
MISSING = {"detail": "Data tidak ditemukan.", "code": "missing"}
CASES = [(method, path, *rule) for (method, path), rule in RULES.items() if rule[0] != ANYONE]
SCOPED = [case for case in CASES if "{" in case[1]]


def prepare(shop):
    shop.run("INSERT INTO jobs(id,org_id,project_id,kind,ref,created) VALUES('JB-1','A',?,'analysis','other',1)", shop.p)
    shop.run("INSERT INTO notes VALUES('NT-1',?,'Catatan','Isi catatan',1)", shop.p)
    shop.run("INSERT INTO invites(id,digest,org_id,role,created_by,created,expires) VALUES('IV-1','d','A','it','US-Ani',1,9e9)")
    shop.ids = {"project_id": shop.p, "ticket_id": "TK-1", "problem_id": shop.pb, "proposal_id": "PR-1", "job_id": "JB-1",
                "note_id": "NT-1", "invite_id": "IV-1", "user_id": "US-Citra", "project": shop.p, "problem": shop.pb,
                "hash": shop.exact["diff_hash"]}


def fill(value, ids):
    if isinstance(value, dict):
        return {k: fill(v, ids) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, ids) for v in value]
    return re.sub(r"\{(\w+)\}", lambda m: ids[m[1]], value) if isinstance(value, str) else value


def test_every_route_has_a_rule(world):
    found = {(method, route.path.removeprefix("/api")) for route in world.router.routes for method in route.methods}
    assert found == set(RULES)
    assert all(route.path.startswith("/api/") for route in world.router.routes)


@pytest.mark.parametrize("role", ["owner", "developer", "it"])
def test_other_organisations_get_the_same_404(shop, role):
    prepare(shop)
    org = shop.org("B")
    shop.user(org, "Eka", "owner")
    before = snapshot(shop)
    for method, path, rule, body in SCOPED:
        stranger = shop.sign_in(org, "Eka")
        shop.run("UPDATE memberships SET role=? WHERE user_id='US-Eka'", role)
        real = stranger.call(method, fill(path, shop.ids), fill(body, shop.ids))
        absent = stranger.call(method, re.sub(r"\{\w+\}", "XX-0", path), fill(body, shop.ids))
        assert (real.status_code, real.json()) == (absent.status_code, absent.json()), (method, path)
        assert real.status_code == (404 if role in RANK[rule] else 403), (method, path, real.text)
        assert role not in RANK[rule] or real.json() == MISSING
    for method, path, rule, body in CASES:
        if "{" not in path and method == "GET" and path != "/github/callback" and role in RANK[rule]:
            text = shop.sign_in(org, "Eka").call(method, path).text
            assert not any(mark in text for mark in (shop.p, shop.pb, "TK-1", "Ani", "Budi", SECRET)), path
    assert snapshot(shop) == before


def test_foreign_ids_in_bodies_and_filters(shop):
    prepare(shop)
    org = shop.org("B")
    eka = shop.user(org, "Eka", "owner")
    mine = shop.project(org, eka, "Toko Eka", access="cloud", repo=True)
    shop.ticket(org, mine, "TK-9")
    shop.problem(org, mine, "TK-9")
    assert eka.no(404, "GET", "/tickets?project=" + shop.p) == MISSING
    assert eka.no(404, "POST", "/tickets/TK-9/link", {"problem_id": shop.pb}) == MISSING
    assert eka.no(404, "POST", "/tickets/TK-9/route", {"to": "explained", "note_id": "NT-1"}) == MISSING
    assert eka.no(404, "POST", "/team/invites", {"role": "it", "projects": [mine, shop.p]}) == MISSING
    assert eka.no(404, "PATCH", "/projects/" + mine, {"contact_id": "US-Ani"}) == MISSING
    assert eka.no(404, "PATCH", f"/projects/{mine}/notes/NT-1", {"title": "Curi"}) == MISSING
    assert [t["id"] for t in eka.ok("GET", "/tickets")["items"]] == ["TK-9"]


@pytest.mark.parametrize("role", ["developer", "it"])
def test_hidden_projects_do_not_exist(shop, role):
    prepare(shop)
    other = shop.project("A", shop.owner, "Gudang")
    limited = shop.user("A", "Fani", role, [other])
    for method, path, rule, body in SCOPED:
        if role in RANK[rule]:
            assert limited.no(404, method, fill(path, shop.ids), fill(body, shop.ids)) == MISSING, (method, path)
    assert [p["id"] for p in limited.ok("GET", "/projects")] == [other]
    assert limited.ok("GET", "/tickets")["items"] == []
    shop.owner.ok("PATCH", "/team/US-Budi", {"projects": [shop.p, other]})
    assert shop.p not in limited.call("GET", "/team").text


@pytest.mark.parametrize("role,name", [("owner", "Ani"), ("developer", "Budi"), ("it", "Citra")])
def test_each_role_gets_exactly_its_routes(shop, role, name):
    prepare(shop)
    person = shop.sign_in("A", name)
    for method, path, rule, body in CASES:
        if role in RANK[rule]:
            continue
        assert person.no(403, method, fill(path, shop.ids), fill(body, shop.ids))["code"] == "role", (method, path)
    for method, path, rule, body in CASES:
        # Reads only here; every allowed write has its own test.
        if role in RANK[rule] and method == "GET" and path not in ("/github/callback", P + "/repo/choices", R + "/patch"):
            response = person.call(method, fill(path, shop.ids))
            assert response.status_code == 200, (path, response.text)
            assert response.headers["cache-control"] == "private, no-store"
            if role == "it":
                assert not any(mark in response.text for mark in (SECRET, "PR-1", "checkout.js", '"toko"')), path


def test_nobody_signed_out_gets_in(shop):
    prepare(shop)
    guest = shop.guest()
    for method, path, _, body in CASES:
        assert guest.no(401, method, fill(path, shop.ids), fill(body, shop.ids))["code"] == "session", (method, path)


def test_it_answers_to_writes_hide_code_too(shop):
    for path, body in (("/tickets/TK-1/note", {"body": "x"}), ("/tickets/TK-1/route", {"to": "code"}),
                       ("/tickets/TK-1/reply", {"body": "x"})):
        response = shop.it.call("POST", path, body)
        assert response.status_code == 200 and SECRET not in response.text and "PR-1" not in response.text
        assert response.json()["problem"] == {"id": shop.pb, "title": None, "status": "proposed", "reports": 1, "proposal_id": None}


def snapshot(shop):
    """Everything a stranger could have changed."""
    with shop.db.read() as db:
        return {table: [tuple(row) for row in db.execute(f"SELECT * FROM {table}")] for table in
                ("projects", "origins", "installs", "notes", "repos", "problems", "tickets", "reads", "events", "jobs",
                 "proposals", "invites", "resets", "audit", "github_links")}
