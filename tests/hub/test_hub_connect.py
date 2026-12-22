"""Repositories, GitHub and alerts."""
import logging
import subprocess
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from tara.core import flow
from tara.hub import alerts

from .test_hub_helpers import HUB, World, shop, world  # noqa: F401

SLACK = "https://hooks.slack.com/services/T000/B000/" + "k" * 24
DISCORD = "https://discord.com/api/webhooks/123456789/" + "k" * 40


@pytest.fixture
def local(tmp_path):
    root = tmp_path / "repos"
    for folder in (root / "toko", tmp_path / "luar"):
        folder.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], check=True)
        (folder / ".git/refs/heads/main").write_text("0" * 40)
    (root / "biasa").mkdir()
    world = World(tmp_path / "data", local_repos=root)
    world.org("A")
    world.owner = world.user("A", "Ani", "owner")
    world.p = world.project("A", world.owner)
    return world


def test_local_repository_must_be_inside_the_allowed_folder(local):
    path = f"/projects/{local.p}/repo/local"
    for bad in ("../luar", "", ".", "biasa", "tidak-ada", str(local.settings.local_repos.parent / "luar"), "toko/../../luar", "a\0b"):
        assert local.owner.no(422, "POST", path, {"path": bad, "branch": "main"})["code"] == "path", bad
    for branch in ("../x", "-x", "a b", "x.lock", "a..b"):
        local.owner.no(422, "POST", path, {"path": "toko", "branch": branch})
    assert local.owner.no(422, "POST", path, {"path": "toko", "branch": "lain"})["code"] == "branch"
    done = local.owner.ok("POST", path, {"path": "toko/", "branch": "main"})
    assert done["repo"]["name"] == "toko" and done["repo"]["kind"] == "local" and done["code_access"] == "off"
    assert local.owner.ok("PATCH", "/projects/" + local.p, {"code_access": "cloud"})["code_access"] == "cloud"


def test_local_repositories_can_be_off(shop):
    assert shop.owner.no(409, "POST", f"/projects/{shop.p}/repo/local", {"path": "x", "branch": "main"})["code"] == "local_off"


def test_disconnecting_retires_work_from_that_repository(shop):
    done = shop.owner.ok("DELETE", f"/projects/{shop.p}/repo")
    assert done["repo"] is None and done["code_access"] == "off"
    assert shop.dev.ok("GET", "/proposals/PR-1")["state"] == "stale"
    assert shop.dev.ok("GET", "/problems/" + shop.pb)["status"] == "open"


def start(shop, person=None):
    url = (person or shop.owner).ok("POST", f"/projects/{shop.p}/repo/github")["url"]
    return parse_qs(urlsplit(url).query)["state"][0]


def back(person, state, code="good", installation="55"):
    return person.call("GET", f"/github/callback?state={state}&code={code}&installation_id={installation}")


def test_github_connection(shop):
    state = start(shop)
    assert state not in str(tuple(shop.one("SELECT * FROM github_links")))
    done = back(shop.owner, state)
    assert done.status_code == 303 and done.headers["location"] == f"{HUB}/#/situs/{shop.p}/kode?pilih=1"
    assert shop.github.calls == [("good", 55)]
    assert back(shop.owner, state).status_code == 403
    path = f"/projects/{shop.p}/repo"
    assert shop.owner.ok("GET", path + "/choices") == {"repos": [{"id": 7, "name": "toko/web", "branch": "main"}]}
    # The verified installation belongs to this session only.
    shop.sign_in("A", "Ani").no(409, "GET", path + "/choices")
    shop.owner.no(404, "POST", path + "/select", {"repo_id": 8, "branch": "main"})
    assert shop.owner.no(422, "POST", path + "/select", {"repo_id": 7, "branch": "hilang"})["code"] == "branch"
    project = shop.owner.ok("POST", path + "/select", {"repo_id": 7, "branch": "develop"})
    assert project["repo"]["name"] == "toko/web" and project["code_access"] == "off"
    assert tuple(shop.one("SELECT kind,installation_id,repo_id,branch FROM repos")) == ("github", 55, 7, "develop")
    shop.owner.no(409, "POST", path + "/select", {"repo_id": 7, "branch": "main"})


def test_github_state_is_bound_and_short(shop):
    second = shop.user("A", "Gita", "owner")
    state = start(shop)
    for thief in (second, shop.sign_in("A", "Ani")):
        assert back(thief, state).status_code == 403
    shop.dev.no(403, "GET", "/github/callback?state=" + state)
    # A stranger's attempt must not spend the real state, but a refused code does.
    assert back(shop.owner, state, code="bad").status_code == 403
    assert back(shop.owner, state).status_code == 403
    assert shop.owner.no(409, "GET", f"/projects/{shop.p}/repo/choices")["code"] == "github_link"
    late = start(shop)
    shop.now += 901
    assert back(shop.owner, late).status_code == 403
    shop.owner = shop.sign_in("A", "Ani")
    for installation in ("0", "1e3", "-4", "9" * 20):
        assert back(shop.owner, start(shop), installation=installation).status_code == 422
    assert back(shop.owner, start(shop), code="").status_code == 422
    # An administrator on GitHub still has to agree, so there is nothing to choose from yet.
    assert back(shop.owner, start(shop), installation="&setup_action=request").status_code == 422
    assert [call for call in shop.github.calls if call[0] == "good"] == []


def test_an_installed_app_connects_another_site(shop):
    """GitHub's install page does not return for an account that already has the app, so authorisation comes first."""
    shop.github.accounts[66] = [{"id": 8, "name": "kantor/hr", "branch": "main", "installation": 66}]
    second = shop.project("A", shop.owner, "Kantor")
    url = shop.owner.ok("POST", f"/projects/{second}/repo/github")["url"]
    assert urlsplit(url).path == "/login/oauth/authorize"
    done = back(shop.owner, parse_qs(urlsplit(url).query)["state"][0], installation="")
    assert done.status_code == 303 and done.headers["location"] == f"{HUB}/#/situs/{second}/kode?pilih=1"
    path = f"/projects/{second}/repo"
    assert shop.owner.ok("GET", path + "/choices")["repos"] == [
        {"id": 7, "name": "toko/web", "branch": "main"}, {"id": 8, "name": "kantor/hr", "branch": "main"}]
    # Each repository keeps its own installation.
    shop.owner.ok("POST", path + "/select", {"repo_id": 8, "branch": "develop"})
    assert shop.github.calls[-1] == ("source", 66, 8, "develop")
    assert tuple(shop.one("SELECT installation_id,repo_id,branch FROM repos WHERE project_id=?", second)) == (66, 8, "develop")


def test_the_first_connection_goes_on_to_install_the_app(shop):
    known, shop.github.accounts = shop.github.accounts, {}
    state = start(shop)
    onward = back(shop.owner, state, installation="")
    url = urlsplit(onward.headers["location"])
    assert onward.status_code == 303 and url.path == "/apps/tara/installations/new"
    fresh = parse_qs(url.query)["state"][0]
    assert fresh != state and back(shop.owner, state).status_code == 403
    shop.owner.no(409, "GET", f"/projects/{shop.p}/repo/choices")
    shop.github.accounts = known
    assert back(shop.sign_in("A", "Ani"), fresh).status_code == 403
    assert back(shop.owner, fresh).headers["location"].endswith("/kode?pilih=1")
    assert shop.github.calls == [("good", None), ("good", 55)]
    assert [repo["id"] for repo in shop.owner.ok("GET", f"/projects/{shop.p}/repo/choices")["repos"]] == [7]


def test_github_not_configured(tmp_path):
    world = World(tmp_path, github_app_id="")
    world.org("A")
    owner = world.user("A", "Ani", "owner")
    project = world.project("A", owner)
    assert owner.no(409, "POST", f"/projects/{project}/repo/github")["code"] == "github_off"
    assert owner.ok("GET", "/session")["github"] == {"configured": False, "install_url": None}


class Channel(list):
    """Records every request that would leave the server."""
    answer = 200

    def __call__(self, request):
        self.append(request)
        return httpx.Response(self.answer, headers={"location": "https://evil.id/"})


@pytest.fixture
def channel(monkeypatch):
    seen = Channel()
    monkeypatch.setattr(alerts, "TRANSPORT", httpx.MockTransport(seen))
    return seen


@pytest.mark.parametrize("url", ["http://hooks.slack.com/services/T000/B000/kkkkkkkk", "https://hooks.slack.com.evil.id/services/T0/B0/kkkkkkkk",
                                 "https://evil.id/#https://discord.com/api/webhooks/1", "https://discord.com/api/webhooks/123456/../../x",
                                 "https://u@discord.com/api/webhooks/12345/kkkkkkkkkkk", DISCORD + "?x=1", DISCORD + "\n"])
def test_only_two_alert_hosts(url):
    assert not alerts.allowed(url)


def test_alert_setting(shop, channel):
    path = f"/projects/{shop.p}/alert"
    assert shop.owner.no(409, "POST", path + "/test")["code"] == "alert"
    shop.owner.no(422, "POST", path, {"url": "https://evil.id/hook"})
    shop.owner.no(422, "POST", path, {})
    assert shop.owner.ok("POST", path, {"url": SLACK})["alert_host"] == "hooks.slack.com"
    assert channel == []
    assert SLACK not in shop.owner.call("GET", "/projects/" + shop.p).text
    assert shop.it.ok("GET", "/projects/" + shop.p)["alert_host"] is None
    assert "kkkk" not in shop.one("SELECT group_concat(detail) FROM audit")
    assert shop.owner.ok("POST", path + "/test") == {"ok": True} and len(channel) == 1
    assert shop.owner.ok("POST", path, {"url": None})["alert_host"] is None


def test_failed_alert_is_quiet(shop, channel, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    shop.run("UPDATE projects SET alert_url=?", SLACK)
    for channel.answer in (500, 302):
        assert alerts.send(shop.ctx, shop.p, "Halo") is False
    assert len(channel) == 2 and all(r.url.host == "hooks.slack.com" for r in channel)
    monkeypatch.setattr(alerts, "TRANSPORT", httpx.MockTransport(lambda request: 1 / 0))
    assert alerts.send(shop.ctx, shop.p, "Halo") is False
    assert "kkkk" not in caplog.text and "services" not in caplog.text


def test_pending_alerts_once_per_ticket(shop, channel):
    shop.ticket("A", shop.p, "TK-2")
    shop.owner.ok("POST", f"/projects/{shop.p}/alert", {"url": DISCORD})
    # The backlog is not announced when alerts are turned on.
    assert alerts.pending(shop.ctx) is False and channel == []
    shop.ticket("A", shop.p, "TK-3", message="Isi rahasia pelapor", reporter_name="Pak Joko")
    shop.ticket("A", shop.p, "TK-4", status="received")
    assert alerts.pending(shop.ctx) is True and alerts.pending(shop.ctx) is False
    [request] = channel
    text = request.content.decode()
    assert all(part in text for part in ("Toko Ani", "TK-3", HUB + "/#/tiket/TK-3")) and '"parse":[]' in text.replace(" ", "")
    assert "rahasia" not in text and "Joko" not in text
    with shop.db.write() as db:
        flow.set_ticket(db, shop.now, "TK-3", "code")
        flow.set_ticket(db, shop.now, "TK-4", "code")
    channel.answer = 500
    assert alerts.pending(shop.ctx) is True and alerts.pending(shop.ctx) is False and len(channel) == 2
    assert all(e["kind"] != "alerted" for e in shop.it.ok("GET", "/tickets/TK-3")["timeline"])


def test_slack_text_cannot_mention_everyone(shop, channel):
    shop.run("UPDATE projects SET alert_url=?", SLACK)
    alerts.send(shop.ctx, shop.p, "<!channel> & co")
    assert "&lt;!channel&gt; &amp; co" in channel[0].content.decode()


def test_a_person_sees_a_page_when_a_github_return_fails(shop):
    """GitHub sends the browser itself to this address, so raw JSON would be a dead end."""
    path = "/api/github/callback?state=<b>x</b>&code=good&installation_id=5"
    page = shop.owner.get(path, headers={"Accept": "text/html,application/xhtml+xml"})
    assert page.status_code >= 400 and page.headers["content-type"].startswith("text/html")
    assert 'href="/"' in page.text and "<b>" not in page.text and page.headers["cache-control"] == "private, no-store"
    assert "detail" in shop.owner.get(path).json()
