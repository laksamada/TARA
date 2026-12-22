"""The local test kit: its panel, its sample sites and the folder it may delete."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient

from kit import process, seed
from kit.panel import read_tag
from kit.process import SITES, KitError, Sites, git, make_repo, remove
from tara.core.settings import ROOT, Settings
from tara.core.web import Refused
from tara.server import create_app

HUB, INTAKE = "http://localhost:8080", "http://127.0.0.1:8080"
TAG = f'<script src="{INTAKE}/widget/v1.js" data-site="pk_0123456789" crossorigin async></script>'


def test_only_one_tara_script_tag_is_accepted():
    assert read_tag(f"\n  {TAG}\n", INTAKE) == TAG and read_tag("  ", INTAKE) == ""
    assert "/widget/1.0.0.js" in read_tag(TAG.replace("v1", "1.0.0"), INTAKE)
    assert "&quot;" in read_tag(TAG.replace(" async", ' data-label="&quot;Bantuan&quot;"'), INTAKE)


@pytest.mark.parametrize("text", [
    "halo", TAG + TAG, TAG + "<p>", "<p></p>" + TAG, TAG + " teks", "<!-- x -->" + TAG, TAG.replace("></script>", ">alert(1)</script>"),
    TAG.replace(INTAKE, "https://jahat.example"), TAG.replace(INTAKE, INTAKE + ".jahat.example"), TAG.replace(INTAKE, INTAKE + "@jahat.example"),
    TAG.replace("/widget/v1.js", "/widget/../sample/x.js"), TAG.replace("/widget/v1.js", "/widget/v1.js?x"), TAG.replace("async", "onload=alert(1)"),
    TAG.replace("async", "src=https://jahat.example/x.js"), TAG.replace("pk_0123456789", "pk_1"), TAG.replace("</script>", ""),
    TAG.replace("script", "iframe"), TAG.replace("http:", "javascript:"), "<script></script>"])
def test_other_markup_is_refused(text):
    with pytest.raises(Refused):
        read_tag(text, INTAKE)


@pytest.fixture
def ports(monkeypatch):
    taken = [socket.create_server(("127.0.0.1", 0)) for _ in SITES]
    found = {site.id: s.getsockname()[1] for site, s in zip(SITES, taken)}
    for s in taken:
        s.close()
    monkeypatch.setattr(process, "PORTS", found)
    return found


def fetch(url, body=None):
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as seen:
            return seen.status, seen.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


@pytest.fixture
def kit(tmp_path, ports):
    settings = Settings(tmp_path / "data", triage_route="scripted", cloud_route="scripted", local_repos=tmp_path / "repos", kit=True)
    app = create_app(settings, background=False)
    app.kit.sites.prepare()
    accounts = tmp_path / "accounts.txt"
    assert seed.seed(app.ctx.db, app.kit.sites, settings, accounts)
    assert not seed.seed(app.ctx.db, app.kit.sites, settings, accounts), "A second start must keep what is there"
    with TestClient(app, base_url=HUB) as client:
        client.app_, client.ports, client.folder = app, ports, tmp_path
        yield client


def sign_in(client, email):
    text = (client.folder / "accounts.txt").read_text(encoding="utf-8")
    password = text.split(email)[1].split("Kata sandi")[1].split()[0]
    seen = client.post("/api/login", json={"email": email, "password": password}, headers={"Origin": HUB})
    assert seen.status_code == 200, seen.text
    csrf = seen.json()["csrf"]
    return lambda status=200, **body: _act(client, csrf, status, body)


def _act(client, csrf, status, body):
    seen = client.post("/api/kit/action", json=body, headers={"Origin": HUB, "X-CSRF-Token": csrf})
    assert seen.status_code == status, seen.text
    return seen.json()


def test_panel(kit):
    """One start of the three sites serves every check, because starting them takes the longest."""
    url = {key: f"http://127.0.0.1:{port}" for key, port in kit.ports.items()}
    assert kit.get("/api/kit/state").status_code == 401
    act = sign_in(kit, "developer@contoh.test")
    state = kit.get("/api/kit/state").json()
    assert state["model"] == "up" and [s["running"] for s in state["sites"]] == [True] * 3
    assert [bool(s["snippet"]) for s in state["sites"]] == [False, True, False]
    assert state["sites"][0]["url"] == url["a"] and state["sites"][0]["approved"] is None

    # The faults are real: large orders fail, small ones work, and the leave receipt breaks after saving.
    order = lambda n: {"items": [{"id": "kopi", "quantity": n}], "city": "Palu"}
    big, small = order(3), order(1)
    status, page = fetch(url["a"] + "/")
    assert status == 200 and "widget" not in page
    assert fetch(url["a"] + "/api/orders", big)[0] == 500 and fetch(url["a"] + "/api/orders", small)[0] == 200

    # A tag appears on that site only, and nothing refused is stored.
    act(html=TAG, action="snippet", site="a")
    assert TAG in fetch(url["a"] + "/")[1] and TAG not in fetch(url["c"] + "/")[1]
    assert act(422, action="snippet", site="a", html="<script src=x></script>")["code"] == "snippet"
    assert TAG in fetch(url["a"] + "/")[1]
    assert act(action="snippet", site="a", html="")["sites"][0]["snippet"] == "" and "widget" not in fetch(url["a"] + "/")[1]
    act(422, action="snippet", site="z")
    act(422, action="format")
    act(422, action="snippet", site="a", html="x" * 3000)

    # The model switch reaches the shared context.
    assert act(action="model_down")["model"] == "down" and kit.app_.ctx.models.down
    assert act(action="model_up")["model"] == "up" and not kit.app_.ctx.models.down

    # Nothing is approved yet. After an approval the exact patch goes in once, and both shops run it.
    assert "disetujui" in act(409, action="release_fix", site="a")["detail"]
    folder = kit.folder / "repos" / "toko"
    path = folder / "toko/shipping.py"
    before = path.read_bytes()
    entry = json.loads((ROOT / "kit/sites/toko/answers.json").read_text(encoding="utf-8"))[0]
    for edit in entry["diagnosis"]["edits"]:
        file = folder / edit["path"]
        assert file.read_text(encoding="utf-8").count(edit["find"]) == 1
        file.write_text(file.read_text(encoding="utf-8").replace(edit["find"], edit["replace"]), encoding="utf-8", newline="")
    diff = git(folder, "diff")
    git(folder, "checkout", "-q", "--", ".")
    assert path.read_bytes() == before
    with kit.app_.ctx.db.write() as db:
        org, user = db.execute("SELECT org_id,user_id FROM memberships LIMIT 1").fetchone()
        db.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,created) VALUES('PJ-T',?,'Toko','pk_toko',?,1)", (org, user))
        db.execute("INSERT INTO repos VALUES('PJ-T','local',NULL,NULL,'toko','main',?,1)", (user,))
        db.execute("INSERT INTO problems(id,org_id,project_id,title,status,created,updated) VALUES('PB-T',?,'PJ-T','x','fixing',1,1)", (org,))
        db.execute("""INSERT INTO proposals(id,org_id,project_id,problem_id,job_id,summary,reason,confidence,base_commit,branch,diff,
            diff_hash,blobs,files,citations,tests,files_read,model,processor,state,decided,created)
            VALUES('PR-T',?,'PJ-T','PB-T','JB','x','x','high','x','main',?,'x','{}','[]','[]','[]','[]','m','p','approved',1,1)""", (org, diff))
    # A colleague's commit next to the fix makes the patch refuse to apply. The files stay as they are.
    # A developer who may see only another site learns nothing about this proposal and cannot install it.
    limit = "UPDATE memberships SET projects=? WHERE user_id=(SELECT id FROM users WHERE email='developer@contoh.test')"
    with kit.app_.ctx.db.write() as db:
        db.execute(limit, ('["PJ-LAIN"]',))
    assert all(s["approved"] is None for s in kit.get("/api/kit/state").json()["sites"])
    assert "disetujui" in act(409, action="release_fix", site="a")["detail"] and path.read_bytes() == before
    with kit.app_.ctx.db.write() as db:
        db.execute(limit, (None,))
    moved = act(action="change_code", site="a")["sites"]
    assert moved[0]["commit"] == moved[2]["commit"] != state["sites"][0]["commit"] and moved[0]["approved"] == "PR-T"
    changed = path.read_bytes()
    assert "tidak cocok" in act(409, action="release_fix", site="a")["detail"] and path.read_bytes() == changed
    git(folder, "reset", "-q", "--hard", "HEAD~1")
    fixed = act(action="release_fix", site="a")["sites"]
    assert fixed[0]["installed"] == fixed[2]["installed"] == "PR-T" and fixed[0]["approved"] is None and fixed[1]["installed"] is None
    assert [fetch(url[key] + "/api/orders", big)[0] for key in ("a", "c")] == [200, 200]
    assert "sudah terpasang" in act(409, action="release_fix", site="a")["detail"]

    # IT staff have no panel.
    with kit.app_.ctx.db.write() as db:
        db.execute("UPDATE memberships SET role='it' WHERE user_id=(SELECT id FROM users WHERE email='developer@contoh.test')")
    act(403, action="model_down")
    assert kit.get("/api/kit/state").status_code == 403 and not kit.app_.ctx.models.down


@pytest.mark.parametrize("name", ["toko", "kantor"])
def test_scripted_answers_match_the_sites(name):
    folder = ROOT / "kit" / "sites" / name
    for entry in json.loads((folder / "answers.json").read_text(encoding="utf-8")):
        text = lambda path: (folder / "repo" / path).read_text(encoding="utf-8")
        assert all((folder / "repo" / path).is_file() for path in entry["select"])
        for cited in entry["diagnosis"]["citations"]:
            assert cited["snippet"] in text(cited["path"]).splitlines()[cited["line"] - 1], cited
        assert all(text(edit["path"]).count(edit["find"]) == 1 for edit in entry["diagnosis"]["edits"])
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "tests"], cwd=folder / "repo", capture_output=True)
    assert done.returncode == 0, done.stderr


def test_a_site_stops_when_the_console_closes(tmp_path):
    """Closing the console ends the parent without any clean-up. The child notices that its input has closed."""
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    repo = tmp_path / "toko"
    make_repo(repo, ROOT / "kit/sites/toko/repo")
    child = subprocess.Popen([sys.executable, str(ROOT / "kit/child.py")], cwd=repo, stdin=subprocess.PIPE,
                             env={**os.environ, "PORT": str(port), "FOOTER_HTML": str(tmp_path / "none"), "PYTHONDONTWRITEBYTECODE": "1"})
    for _ in range(100):
        with socket.socket() as seen:
            if seen.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(.05)
    child.stdin.close()
    assert child.wait(10) is not None


def test_reset_deletes_only_its_own_folder(tmp_path):
    base = tmp_path / "var" / "kit"
    (tmp_path / "var" / "hub").mkdir(parents=True)
    (tmp_path / "var" / "hub" / "hub.db").write_text("x")
    remove(tmp_path)     # nothing there yet
    make_repo(base / "repos" / "toko", ROOT / "kit/sites/toko/repo")
    make_repo(base / "repos" / "toko", ROOT / "kit/sites/kantor/repo")
    assert not (base / "repos/toko/cuti").exists(), "An existing repository is kept"
    remove(tmp_path)
    assert not base.exists() and (tmp_path / "var/hub/hub.db").exists()


def test_reset_does_not_follow_a_link(tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "keep").write_text("x")
    (tmp_path / "root" / "var").mkdir(parents=True)
    link = tmp_path / "root" / "var" / "kit"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target)
    with pytest.raises(KitError):
        remove(tmp_path / "root")
    assert (target / "keep").exists()


def test_a_broken_site_is_reported(tmp_path, ports):
    sites = Sites(tmp_path, ports)
    sites.prepare()
    (tmp_path / "repos/toko/server.py").write_text("raise SystemExit(3)")
    with pytest.raises(KitError, match="a.log"):
        sites.start_all()
    sites.stop_all()
    assert not any(sites.running(site) for site in SITES)
