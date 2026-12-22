"""GitHub is always a stand-in here. No request leaves this computer."""
import base64
import json
import re
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from tara.core.settings import Settings
from tara.repo.base import RepoError, blob_id
from tara.repo.github import GitHub

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
pem = lambda key: key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())
HEAD, OLD = "a" * 40, "b" * 40
USER, READER = "user-token-0001", "reader-token-0001"
FILES = {"src/a.js": b"let a = 1;\n", "src/caf\u00e9.js": "é\n".encode(), ".env": b"A=1\n"}


class Hub:
    """Answers like GitHub for one installation (55) with one repository (7)."""
    def __init__(self, tmp_path, now=1_800_000_000):
        (tmp_path / "app.pem").write_bytes(pem(KEY))
        self.settings = Settings(tmp_path, github_app_id="123", github_slug="tara-app", github_client_id="Iv1.abc",
                                 github_client_secret="client-hush", github_key_file=tmp_path / "app.pem")
        self.now, self.requests, self.live, self.replace = now, [], set(), {}
        self.repos = [{"id": 7, "full_name": "toko/web", "default_branch": "main", "private": True}]
        self.tree = [{"path": p, "mode": "100644", "type": "blob", "sha": blob_id(d), "size": len(d)} for p, d in FILES.items()]
        self.github = GitHub(self.settings, httpx.MockTransport(self), clock=lambda: self.now)

    def __call__(self, request):
        self.requests.append(request)
        path = request.url.path
        key = request.method + " " + path
        for pattern, answer in self.replace.items():
            if re.fullmatch(pattern, key):
                return answer(request) if callable(answer) else answer
        auth = request.headers.get("authorization")
        body = json.loads(request.content) if request.content else None
        if request.url.host == "github.com":
            assert key == "POST /login/oauth/access_token" and auth is None
            assert (body["client_id"], body["client_secret"]) == ("Iv1.abc", "client-hush")
            if body["code"] != "good":
                return httpx.Response(200, json={"error": "bad_verification_code"})
            self.live.add(USER)
            return httpx.Response(200, json={"access_token": USER, "token_type": "bearer", "scope": ""})
        assert request.url.host == "api.github.com" and request.url.scheme == "https"
        if key == "DELETE /applications/Iv1.abc/token":
            assert auth == "Basic " + base64.b64encode(b"Iv1.abc:client-hush").decode()
            self.live.discard(body["access_token"])
            return httpx.Response(204)
        if path.startswith("/user/"):
            assert auth == "Bearer " + USER and USER in self.live
            if path != "/user/installations/55/repositories":
                return httpx.Response(404, json={})
            page = int(request.url.params["page"])
            return httpx.Response(200, json={"total_count": len(self.repos), "repositories": self.repos[(page - 1) * 100:page * 100]})
        if key == "POST /app/installations/55/access_tokens":
            self.check_jwt(auth)
            assert body == {"repository_ids": [7], "permissions": {"contents": "read"}}
            self.live.add(READER)
            return httpx.Response(201, json={"token": READER, "permissions": {"contents": "read", "metadata": "read"}})
        assert auth == "Bearer " + READER and READER in self.live, key
        if key == "DELETE /installation/token":
            self.live.discard(READER)
            return httpx.Response(204)
        if key == "GET /repositories/7/git/ref/heads/main":
            return httpx.Response(200, json={"ref": "refs/heads/main", "object": {"type": "commit", "sha": HEAD}})
        if key in (f"GET /repositories/7/git/trees/{HEAD}", f"GET /repositories/7/git/trees/{OLD}"):
            assert request.url.params["recursive"] == "1"
            return httpx.Response(200, json={"sha": HEAD, "tree": self.tree, "truncated": False})
        for data in FILES.values():
            if key == "GET /repositories/7/git/blobs/" + blob_id(data):
                assert request.headers["accept"] == "application/vnd.github.raw+json"
                return httpx.Response(200, content=data)
        return httpx.Response(404, json={"message": "Not Found"})

    def check_jwt(self, auth):
        head, claims, signature = auth.removeprefix("Bearer ").split(".")
        decode = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        KEY.public_key().verify(decode(signature), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
        assert json.loads(decode(head)) == {"alg": "RS256", "typ": "JWT"}
        # GitHub refuses more than ten minutes, and a clock that runs a little ahead.
        assert json.loads(decode(claims)) == {"iat": self.now - 60, "exp": self.now + 540, "iss": "123"}


@pytest.fixture
def hub(tmp_path):
    return Hub(tmp_path)


def test_install_address(hub):
    url = urlsplit(hub.github.install_url("a b&c"))
    assert (url.netloc, url.path, parse_qs(url.query)) == ("github.com", "/apps/tara-app/installations/new", {"state": ["a b&c"]})


def test_authorisation_address(hub):
    url = urlsplit(hub.github.authorize_url("a b&c"))
    assert (url.netloc, url.path) == ("github.com", "/login/oauth/authorize")
    assert parse_qs(url.query) == {"client_id": ["Iv1.abc"], "state": ["a b&c"],
                                   "redirect_uri": ["http://localhost:8080/api/github/callback"]}


def test_every_installation_of_the_person(hub):
    listing = "GET /user/installations"
    hub.replace["GET /user/installations/66/repositories"] = httpx.Response(200, json={"repositories": [
        {"id": 8, "full_name": "kantor/hr", "default_branch": "trunk"}]})
    rows = [{"id": 55, "suspended_at": None}, {"id": 66, "suspended_at": None}, {"id": 77, "suspended_at": "2026-01-01T00:00:00Z"}]
    hub.replace[listing] = httpx.Response(200, json={"total_count": 3, "installations": rows})
    assert hub.github.installation_repos("good") == [
        {"id": 7, "name": "toko/web", "branch": "main", "installation": 55},
        {"id": 8, "name": "kantor/hr", "branch": "trunk", "installation": 66}]
    assert hub.live == set()
    hub.replace[listing] = httpx.Response(200, json={"total_count": 0, "installations": []})
    assert hub.github.installation_repos("good") == []
    for wrong in ([], {}, {"installations": 5}, {"installations": [5]}, {"installations": [{"id": "55"}]}):
        hub.replace[listing] = httpx.Response(200, json=wrong)
        with pytest.raises(RepoError):
            hub.github.installation_repos("good")
    assert hub.live == set()


def test_a_refused_installation_does_not_hide_the_others(hub):
    """One organisation may refuse this person's token while the others answer."""
    refused = httpx.Response(403, json={})
    hub.replace["GET /user/installations/66/repositories"] = refused
    hub.replace["GET /user/installations"] = httpx.Response(200, json={"installations": [{"id": 66}, {"id": 55}]})
    assert [r["id"] for r in hub.github.installation_repos("good")] == [7]
    with pytest.raises(RepoError):
        hub.github.installation_repos("good", 66)
    hub.replace["GET /user/installations/55/repositories"] = refused
    with pytest.raises(RepoError):
        hub.github.installation_repos("good")
    assert hub.live == set()


def test_choices_come_from_the_persons_own_access(hub):
    assert hub.github.installation_repos("good", 55) == [{"id": 7, "name": "toko/web", "branch": "main", "installation": 55}]
    assert hub.live == set()
    with pytest.raises(RepoError):
        hub.github.installation_repos("stolen", 55)
    # A valid person who cannot see installation 56 gets nothing, and the token is still given back.
    with pytest.raises(RepoError):
        hub.github.installation_repos("good", 56)
    assert hub.live == set()
    count = len(hub.requests)
    for wrong in (0, -1, "55", True, 10**18):
        with pytest.raises(RepoError):
            hub.github.installation_repos("good", wrong)
    assert len(hub.requests) == count


def test_every_page_of_repositories(hub):
    hub.repos = [{"id": n, "full_name": f"toko/r{n}", "default_branch": "main"} for n in range(1, 251)]
    assert [r["id"] for r in hub.github.installation_repos("good", 55)] == list(range(1, 251))


def test_snapshot_reads_one_repository_and_gives_the_token_back(hub):
    snap = hub.github.source(55, 7, "main").snapshot()
    assert (snap.commit, [e.path for e in snap.files()]) == (HEAD, ["src/a.js", "src/café.js"]) and hub.live == set()
    assert snap.texts(["src/a.js", "src/café.js", ".env"]) == {"src/a.js": "let a = 1;\n", "src/café.js": "é\n"}
    assert hub.live == set() and not any(blob_id(FILES[".env"]) in str(r.url) for r in hub.requests)
    assert hub.github.source(55, 7, "main").snapshot(OLD).commit == OLD
    assert not [r for r in hub.requests if READER in str(r.url) or "client-hush" in str(r.url)]


def test_blobs_and_branch_check(hub):
    source = hub.github.source(55, 7, "main")
    assert source.blobs(["src/a.js", "gone.js"]) == (HEAD, {"src/a.js": blob_id(FILES["src/a.js"]), "gone.js": None})
    hub.requests.clear()
    assert source.blobs([]) == (HEAD, {})
    assert not [r for r in hub.requests if "/trees/" in r.url.path] and hub.live == set()
    with pytest.raises(RepoError, match="tidak ditemukan"):
        hub.github.source(55, 7, "hilang").blobs([])
    for branch in ("../../x", "a?b", "a b", "x..y", ""):
        with pytest.raises(RepoError):
            hub.github.source(55, 7, branch)
    for commit in ("main", "a" * 39, HEAD + "/x"):
        with pytest.raises(RepoError):
            source.snapshot(commit)


REF, TREE, BLOB = "GET /repositories/7/git/ref/.*", "GET /repositories/7/git/trees/.*", "GET /repositories/7/git/blobs/.*"
TOKENS = "POST /app/installations/55/access_tokens"
WRONG = {
    "redirect": (REF, httpx.Response(302, headers={"location": "https://evil.example/x"})),
    "tree redirect": (TREE, httpx.Response(301, headers={"location": "https://api.github.com/repositories/8/git/trees/x"})),
    "server error": (TREE, httpx.Response(500)),
    "not json": (TREE, httpx.Response(200, content=b"<html>")),
    "deep json": (TREE, httpx.Response(200, content=b"[" * 100000)),
    "wrong shape": (TREE, httpx.Response(200, json=[1])),
    "truncated": (TREE, httpx.Response(200, json={"tree": [], "truncated": True})),
    "tag instead of commit": (REF, httpx.Response(200, json={"object": {"type": "tag", "sha": HEAD}})),
    "path in the sha": (REF, httpx.Response(200, json={"object": {"type": "commit", "sha": "../../x"}})),
    "many refs": (REF, httpx.Response(200, json=[{"ref": "refs/heads/main2"}])),
    "compressed": (TREE, httpx.Response(200, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(b"\x1f\x8b"))),
    "wider permission": (TOKENS, httpx.Response(201, json={"token": READER, "permissions": {"contents": "write", "metadata": "read"}})),
    "extra permission": (TOKENS, httpx.Response(201, json={"token": READER, "permissions": {"contents": "read", "issues": "read"}})),
    "no permission list": (TOKENS, httpx.Response(201, json={"token": READER})),
    "token with a line break": (TOKENS, httpx.Response(201, json={"token": "abcdefghijk\r\nX: y", "permissions": {"contents": "read"}})),
    "suspended": (TOKENS, httpx.Response(403, json={"message": "suspended"})),
}


@pytest.mark.parametrize("name", WRONG)
def test_unexpected_answers_stop_the_reading(name, hub, caplog):
    pattern, answer = WRONG[name]
    hub.replace[pattern] = answer
    if "permission" in name:
        hub.live.add(READER)
    with pytest.raises(RepoError) as caught:
        hub.github.source(55, 7, "main").snapshot()
    assert hub.live == set(), "the token must be given back"
    assert {r.url.host for r in hub.requests} == {"api.github.com"}
    for secret in (READER, "client-hush", "evil.example"):
        assert secret not in str(caught.value) + caplog.text


def test_size_limits(hub):
    source = hub.github.source(55, 7, "main")
    snap = source.snapshot()
    hub.replace[BLOB] = lambda request: httpx.Response(200, stream=httpx.ByteStream(b"x" * (201 * 1024)))
    with pytest.raises(RepoError, match="terlalu besar"):
        snap.texts(["src/a.js"])
    hub.replace[BLOB] = httpx.Response(200, content=b"let a = 2;\n")
    with pytest.raises(RepoError, match="tidak sesuai"):        # Not the bytes that the commit names.
        snap.texts(["src/a.js"])
    assert hub.live == set()


def test_hostile_tree_entries_are_left_out(hub):
    good = hub.tree[0]
    hub.tree = [good, {**good, "path": "link.js", "mode": "120000"}, {**good, "path": "sub", "mode": "160000", "type": "commit"},
                {**good, "path": "../up.js"}, {**good, "path": "/abs.js"}, {**good, "path": 5}, {**good, "path": "s.js", "sha": "x/../y"},
                {**good, "path": "n.js", "size": -1}, {**good, "path": "t.js", "size": True}, "text", None]
    assert [e.path for e in hub.github.source(55, 7, "main").snapshot().files()] == ["src/a.js"]


def test_network_failure_and_refused_revocation(hub, caplog):
    def broken(request):
        raise httpx.ConnectError("https://api.github.com?token=" + READER)
    hub.replace[TREE] = broken
    with pytest.raises(RepoError) as caught:
        hub.github.source(55, 7, "main").snapshot()
    assert READER not in str(caught.value) + caplog.text
    hub.replace = {"DELETE .*": httpx.Response(500)}
    assert hub.github.source(55, 7, "main").snapshot().commit == HEAD
    assert "could not be revoked" in caplog.text


def test_stop_file(hub):
    snap = hub.github.source(55, 7, "main").snapshot()
    (hub.settings.data / "STOP").touch()
    hub.requests.clear()
    for read in (hub.github.source(55, 7, "main").snapshot, lambda: hub.github.source(55, 7, "main").blobs([]), lambda: snap.texts(["src/a.js"])):
        with pytest.raises(RepoError, match="dihentikan"):
            read()
    assert hub.requests == []


def test_switching_access_off_ends_a_long_download(hub):
    data = {f"src/f{n}.js": b"const n = %d;\n" % n for n in range(300)}
    by_id = {blob_id(d): d for d in data.values()}
    hub.tree = [{"path": p, "mode": "100644", "type": "blob", "sha": blob_id(d), "size": len(d)} for p, d in data.items()]
    hub.replace[BLOB] = lambda request: httpx.Response(200, content=by_id[request.url.path.rsplit("/", 1)[1]])
    blobs = lambda: [r for r in hub.requests if "/git/blobs/" in r.url.path]
    source = hub.github.source(55, 7, "main")
    source.allowed = lambda: None
    snap = source.snapshot()

    def off_after_ten():
        if len(blobs()) >= 10:
            raise RepoError("Akses kode situs ini masih mati.")
    source.allowed = off_after_ten
    with pytest.raises(RepoError, match="masih mati"):
        snap.texts(list(data))
    assert len(blobs()) < 10 + source.PARALLEL and hub.live == set()
    hub.requests.clear()

    def off():
        raise RepoError("Akses kode situs ini masih mati.")
    source.allowed = off
    for read in (source.snapshot, lambda: source.blobs([]), lambda: snap.texts(list(data))):
        with pytest.raises(RepoError, match="masih mati"):
            read()
    assert hub.requests == []


@pytest.mark.parametrize("content", [None, b"not a key", pem(ec.generate_private_key(ec.SECP256R1()))])
def test_unusable_app_key(hub, content):
    file = hub.settings.github_key_file
    file.unlink() if content is None else file.write_bytes(content)
    with pytest.raises(RepoError, match="Kunci GitHub App"):
        hub.github.source(55, 7, "main").snapshot()
    assert hub.requests == []


def test_many_files_are_read_side_by_side(hub):
    data = {f"src/f{n}.js": b"const n = %d;\n" % n for n in range(120)}
    by_id = {blob_id(d): d for d in data.values()}
    hub.tree = [{"path": p, "mode": "100644", "type": "blob", "sha": blob_id(d), "size": len(d)} for p, d in data.items()]

    def slow(request):
        time.sleep(0.01)
        return httpx.Response(200, content=by_id[request.url.path.rsplit("/", 1)[1]])
    hub.replace[BLOB] = slow
    snap = hub.github.source(55, 7, "main").snapshot()
    assert snap.texts(list(data)) == {p: d.decode() for p, d in data.items()}


def test_the_package_is_loaded_only_for_github():
    import subprocess
    import sys
    code = "import sys, tara.repo.github, tara.repo.sources, tara.analysis.run; sys.exit('cryptography' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=Settings.load.__func__.__globals__["ROOT"]).returncode == 0
