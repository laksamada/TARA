"""Read-only GitHub App. Each reading step gets its own short token for one repository and gives it back."""
import base64
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.parse import quote, urlencode

import httpx

from .base import FILE_BYTES, Entry, RepoError, Snapshot, Source, blob_id

LOG = logging.getLogger("tara")
API, SITE = "https://api.github.com", "https://github.com"
SMALL, TREE = 2 * 1024 * 1024, 40 * 1024 * 1024
SECONDS = 60
PAGES = 10          # 1,000 repositories in one installation
UNREACHABLE = "GitHub tidak bisa dihubungi atau menolak permintaan ini."
SHA = re.compile(r"[0-9a-f]{40}")
TOKEN = re.compile(r"[\x21-\x7e]{10,1000}")


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _wrong():
    return RepoError("Jawaban GitHub tidak sesuai. Coba lagi nanti.")


def _json(data):
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise _wrong() from None


def _token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise _wrong()
    return value


def _id(value):
    if type(value) is not int or not 0 < value < 10**18:
        raise RepoError("Nomor repository GitHub tidak sesuai.")
    return value


class GitHub:
    def __init__(self, settings, transport=None, clock=time.time):
        self.settings, self.transport, self.clock = settings, transport, clock

    # Transport

    def client(self):
        # A redirect could carry a token to another host, so none is followed.
        return httpx.Client(timeout=httpx.Timeout(20, connect=10), follow_redirects=False, trust_env=False,
                            transport=self.transport, headers={"User-Agent": "tara", "Accept-Encoding": "identity"})

    def call(self, client, method, url, *, auth, limit=SMALL, body=None, accept="application/vnd.github+json", ok=(200,)):
        """One request to a fixed host. Bounded in size and time. Error text never repeats the answer."""
        headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"} | ({"Authorization": auth} if auth else {})
        content, start = bytearray(), time.monotonic()
        try:
            with client.stream(method, url, headers=headers, json=body) as reply:
                if reply.status_code not in ok:
                    LOG.warning("GitHub answered %s to %s", reply.status_code, method)
                    raise RepoError({404: "Repository atau cabang tidak ditemukan di GitHub, atau izinnya sudah dicabut.",
                                     401: "GitHub menolak kunci aplikasi atau izinnya sudah dicabut."}
                                    .get(reply.status_code, UNREACHABLE))
                if reply.headers.get("content-encoding", "identity") != "identity":
                    raise _wrong()
                for part in reply.iter_bytes():
                    content += part
                    if len(content) > limit:
                        raise RepoError("Jawaban GitHub terlalu besar untuk diperiksa Tara.")
                    if time.monotonic() - start > SECONDS:
                        raise RepoError(UNREACHABLE)
        except httpx.HTTPError as error:
            LOG.warning("GitHub request failed (%s)", type(error).__name__)
            raise RepoError(UNREACHABLE) from None
        return bytes(content)

    # Connecting

    def authorize_url(self, state):
        """The first step. It also works when the app is already installed, where GitHub's install page never returns."""
        return f"{SITE}/login/oauth/authorize?" + urlencode({
            "client_id": self.settings.github_client_id, "state": state,
            "redirect_uri": self.settings.hub_origin + "/api/github/callback"})

    def install_url(self, state):
        return f"{SITE}/apps/{quote(self.settings.github_slug, safe='')}/installations/new?" + urlencode({"state": state})

    def installation_repos(self, code, installation_id=None):
        """Repositories that the person behind `code` may see in this installation, or in all of theirs.

        installation_id comes from a query string, so only GitHub's answer to that person's own token proves access.
        """
        if installation_id is not None:
            _id(installation_id)
        s = self.settings
        with self.client() as client:
            answer = _json(self.call(client, "POST", SITE + "/login/oauth/access_token", auth=None, accept="application/json",
                                     body={"client_id": s.github_client_id, "client_secret": s.github_client_secret, "code": code}))
            if not isinstance(answer, dict) or answer.get("error") or "access_token" not in answer:
                raise RepoError("GitHub tidak menerima kode masuk ini. Mulai lagi dari halaman situs.")
            token = _token(answer["access_token"])
            try:
                auth = "Bearer " + token
                if installation_id:
                    return self._visible(client, auth, installation_id)
                return self._all_visible(client, auth)
            finally:
                basic = "Basic " + base64.b64encode(f"{s.github_client_id}:{s.github_client_secret}".encode()).decode()
                self._forget(client, f"{API}/applications/{quote(s.github_client_id, safe='')}/token", basic, {"access_token": token})

    def _installations(self, client, auth):
        answer = _json(self.call(client, "GET", f"{API}/user/installations?per_page=100", auth=auth))
        try:
            return [_id(row["id"]) for row in answer["installations"] if not row.get("suspended_at")]
        except (KeyError, TypeError, AttributeError):
            raise _wrong() from None

    def _all_visible(self, client, auth):
        """One account that refuses must not hide the repositories of the others."""
        ids, found, errors = self._installations(client, auth), [], []
        for one in ids:
            try:
                found += self._visible(client, auth, one)
            except RepoError as error:
                LOG.warning("GitHub installation %s was left out of the list", one)
                errors.append(error)
        if errors and len(errors) == len(ids):
            raise errors[0]
        return found

    def _visible(self, client, auth, installation_id):
        found = []
        for page in range(1, PAGES + 1):
            url = f"{API}/user/installations/{installation_id}/repositories?per_page=100&page={page}"
            answer = _json(self.call(client, "GET", url, auth=auth, limit=TREE))
            try:
                rows = answer["repositories"]
                found += [{"id": _id(r["id"]), "name": str(r["full_name"])[:200], "branch": str(r["default_branch"])[:200],
                           "installation": installation_id}
                          for r in rows]
            except (KeyError, TypeError):
                raise _wrong() from None
            if len(rows) < 100:
                break
        return found

    def _forget(self, client, url, auth, body=None):
        """Give a token back. It expires by itself, so a failure here must not hide the real result."""
        try:
            self.call(client, "DELETE", url, auth=auth, body=body, ok=(204,))
        except RepoError:
            LOG.warning("A GitHub token could not be revoked")

    # Reading

    def app_jwt(self):
        try:
            # Only GitHub needs this package.
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding, rsa
            key = serialization.load_pem_private_key(self.settings.github_key_file.read_bytes(), password=None)
            if not isinstance(key, rsa.RSAPrivateKey):
                raise ValueError("not an RSA key")
        except (ImportError, OSError, ValueError, TypeError, AttributeError) as error:
            LOG.warning("The GitHub App key cannot be used (%s)", type(error).__name__)
            raise RepoError("Kunci GitHub App di server tidak bisa dipakai.") from None
        now = int(self.clock())
        claims = {"iat": now - 60, "exp": now + 540, "iss": self.settings.github_app_id}
        signed = ".".join(_b64(json.dumps(part, separators=(",", ":")).encode()) for part in ({"alg": "RS256", "typ": "JWT"}, claims))
        return signed + "." + _b64(key.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256()))

    @contextmanager
    def reading(self, installation_id, repo_id):
        """A client and an authorisation for one repository, contents only, revoked on the way out."""
        with self.client() as client:
            answer = _json(self.call(client, "POST", f"{API}/app/installations/{_id(installation_id)}/access_tokens",
                                     auth="Bearer " + self.app_jwt(), ok=(201,),
                                     body={"repository_ids": [_id(repo_id)], "permissions": {"contents": "read"}}))
            token = _token(answer.get("token") if isinstance(answer, dict) else None)
            try:
                # Metadata is always included by GitHub. Anything else means the token was not narrowed.
                granted = answer.get("permissions")
                if not isinstance(granted, dict) or {**granted, "metadata": "read"} != {"contents": "read", "metadata": "read"}:
                    raise RepoError("GitHub memberi izin yang berbeda dari yang diminta, jadi kode tidak dibaca.")
                yield client, "Bearer " + token
            finally:
                self._forget(client, API + "/installation/token", "Bearer " + token)

    def source(self, installation_id, repo_id, branch):
        return Remote(self, _id(installation_id), _id(repo_id), branch)


class Remote(Source):
    BULK = 300
    PARALLEL = 8

    def __init__(self, app, installation_id, repo_id, branch):
        super().__init__(app.settings, branch)
        self.app, self.key, self.url = app, (installation_id, repo_id), f"{API}/repositories/{repo_id}"

    def get(self, client, auth, path, **options):
        """Every read of the repository. Checked each time, so that switching access off also ends a long download."""
        self.ready()
        return self.app.call(client, "GET", self.url + path, auth=auth, **options)

    def _head(self, client, auth):
        """The branch may not exist. git/ref answers only for the exact name."""
        answer = _json(self.get(client, auth, "/git/ref/heads/" + quote(self.branch, safe="/")))
        try:
            kind, sha = answer["object"]["type"], answer["object"]["sha"]
        except (KeyError, TypeError):
            raise _wrong() from None
        if kind != "commit" or not isinstance(sha, str) or not SHA.fullmatch(sha):
            raise _wrong()
        return sha

    def _tree(self, client, auth, commit):
        answer = _json(self.get(client, auth, f"/git/trees/{commit}?recursive=1", limit=TREE))
        if not isinstance(answer, dict) or not isinstance(answer.get("tree"), list):
            raise _wrong()
        if answer.get("truncated"):
            raise RepoError("Repository ini terlalu besar untuk diperiksa Tara.")
        entries = []
        for item in answer["tree"]:
            if not isinstance(item, dict) or item.get("mode") not in ("100644", "100755") or item.get("type") != "blob":
                continue
            path, size, sha = item.get("path"), item.get("size"), item.get("sha")
            if isinstance(path, str) and type(size) is int and size >= 0 and isinstance(sha, str) and SHA.fullmatch(sha):
                entries.append(Entry(path, size, sha))
        return entries

    def snapshot(self, commit=None):
        self.ready()
        if commit is not None and not SHA.fullmatch(commit):
            raise RepoError("Versi kode yang diminta tidak dikenal.")
        with self.app.reading(*self.key) as (client, auth):
            commit = commit or self._head(client, auth)
            entries = self._tree(client, auth, commit)
        return Snapshot(commit, self.branch, entries, self.fetch, self.BULK)

    def fetch(self, entries):
        self.ready()
        with self.app.reading(*self.key) as (client, auth), ThreadPoolExecutor(self.PARALLEL) as pool:
            def one(entry):
                data = self.get(client, auth, "/git/blobs/" + entry.blob, limit=FILE_BYTES,
                                accept="application/vnd.github.raw+json")
                if blob_id(data) != entry.blob:
                    raise _wrong()
                return entry.path, data
            jobs = [pool.submit(one, entry) for entry in entries]
            try:
                return dict(job.result() for job in jobs)
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise

    def blobs(self, paths):
        """Without paths this still proves that the branch exists, which is all a new connection needs."""
        if paths:
            return super().blobs(paths)
        self.ready()
        with self.app.reading(*self.key) as (client, auth):
            return self._head(client, auth), {}
