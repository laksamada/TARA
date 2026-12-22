"""Where a snapshot comes from: a folder on this server, the shipped sample shop, or GitHub."""
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from tempfile import TemporaryFile

from tara.core.settings import ROOT

from .base import STOPPED, Entry, RepoError, Snapshot, Source, blob_id

SAMPLE = ROOT / "tara" / "repo" / "sample" / "repo"
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
UNREADABLE = "Repository lokal ini tidak bisa dibaca. Periksa folder dan cabangnya."
LIST_BYTES = 64 * 1024 * 1024
# The repository's own config is untrusted. These settings outrank it, and no command below runs hooks or filters.
SAFE = ("--no-pager", "--no-replace-objects", "--no-optional-locks", "-c", "core.fsmonitor=false",
        "-c", "core.hooksPath=" + os.devnull, "-c", "protocol.allow=never",
        # The operator allowed this folder. A mounted disk often belongs to another account.
        "-c", "safe.directory=*")


def _environment():
    keep = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR") if name in os.environ}
    return keep | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ATTR_NOSYSTEM": "1",
                   "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}


def _linked(folder):
    with os.scandir(folder) as entries:
        return any(e.is_symlink() or e.is_junction() or e.is_dir() and _linked(e.path) for e in entries)


def _contained(git, root):
    """Git can take its objects from elsewhere. Those places must be inside the allowed folder too."""
    if (git / "commondir").exists() or not (git / "refs").resolve().is_relative_to(root):
        return False
    stores, seen = [git / "objects"], set()
    while stores:
        store = stores.pop().resolve()
        if store in seen:
            continue
        seen.add(store)
        if not store.is_relative_to(root) or _linked(store):
            return False
        listed = store / "info" / "alternates"
        if listed.exists():
            others = [line for line in listed.read_bytes().decode().split("\n") if line and not line.startswith("#")]
            if any(line.startswith('"') for line in others):        # Git unquotes such a line.
                return False
            stores += [Path(os.path.normpath(store / line)) for line in others]      # Git drops ".." before it follows links.
    return True


class Local(Source):
    """Reads objects with git. Never a checkout, so nothing from the repository is written or run."""
    BULK = 4000

    def __init__(self, settings, name, branch):
        super().__init__(settings, branch)
        self.name = name

    def folder(self):
        """Resolved again for every command, because a link can be replaced after the repository was connected."""
        root = self.settings.local_repos
        if root is None:
            raise RepoError("Server ini belum mengizinkan repository lokal.")
        try:
            root = root.resolve()
            git = (root / self.name / ".git").resolve()
            inside = git.is_relative_to(root) and git.parent != root and git.is_dir() and _contained(git, root)
        except (OSError, ValueError):
            inside = False
        if not inside:
            raise RepoError("Folder repository tidak ditemukan di tempat yang diizinkan server.")
        return git

    def git(self, *args, feed=b"", limit=4096, seconds=30):
        self.ready()
        program = shutil.which("git")
        if program is None:
            raise RepoError("Git belum terpasang di server ini, jadi repository lokal tidak bisa dibaca.")
        command = [program, *SAFE, "--git-dir=" + str(self.folder()), *args]
        with TemporaryFile() as given:
            given.write(feed)
            given.seek(0)
            try:
                process = subprocess.Popen(command, stdin=given, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           env=_environment(), cwd=self.settings.local_repos,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                raise RepoError(UNREADABLE) from None
            clock = threading.Timer(seconds, process.kill)
            clock.start()
            try:
                with process:
                    output = process.stdout.read(limit + 1)
                    if len(output) > limit:
                        process.kill()
            finally:
                clock.cancel()
        if len(output) > limit:
            raise RepoError("Repository ini terlalu besar untuk diperiksa Tara.")
        if process.returncode:
            raise RepoError(UNREADABLE)
        return output

    def current_branch(self):
        """The branch checked out in this folder. Only the evaluation command needs it."""
        return self.git("symbolic-ref", "--quiet", "--short", "HEAD").decode("utf-8", "replace").strip()

    def commit(self, name):
        found = self.git("rev-parse", "--verify", "--quiet", "--end-of-options", name + "^{commit}").decode("ascii", "replace").strip()
        if not COMMIT.fullmatch(found):
            raise RepoError(UNREADABLE)
        return found

    def snapshot(self, commit=None):
        if commit is not None and not COMMIT.fullmatch(commit):
            raise RepoError("Versi kode yang diminta tidak dikenal.")
        commit = self.commit(commit or "refs/heads/" + self.branch)
        entries = []
        for record in self.git("ls-tree", "-r", "-z", "-l", "--full-tree", commit, limit=LIST_BYTES).split(b"\0"):
            head, _, path = record.partition(b"\t")
            parts = head.split()
            # Symlinks and submodules have other modes.
            if len(parts) != 4 or parts[0] not in (b"100644", b"100755") or parts[1] != b"blob" or not parts[3].isdigit():
                continue
            try:
                entries.append(Entry(path.decode("utf-8"), int(parts[3]), parts[2].decode("ascii")))
            except UnicodeDecodeError:
                continue
        return Snapshot(commit, self.branch, entries, self.fetch, self.BULK)

    def fetch(self, entries):
        ids = list(dict.fromkeys(e.blob for e in entries))
        limit = sum(e.size for e in entries) + 200 * len(ids)
        output = self.git("cat-file", "--batch", feed="".join(i + "\n" for i in ids).encode(), limit=limit, seconds=60)
        found, at = {}, 0
        while at < len(output):
            end = output.index(b"\n", at)
            head, at = output[at:end].split(), end + 1
            if len(head) == 3:          # A missing object has two fields and no content.
                size = int(head[2])
                found[head[0].decode("ascii")] = output[at:at + size]
                at += size + 1
        return {e.path: found[e.blob] for e in entries if e.blob in found}


class Sample(Source):
    """The shop that every organisation starts with. Its commit is a hash of what it contains."""
    def snapshot(self, commit=None):
        self.ready()
        data = {}
        for file in sorted(SAMPLE.rglob("*")):
            if file.is_file() and not file.is_symlink():
                # A Windows checkout of Tara itself may hold CRLF. The sample is the same everywhere.
                data[file.relative_to(SAMPLE).as_posix()] = file.read_bytes().replace(b"\r\n", b"\n")
        if not data:
            raise RepoError("Repository contoh tidak ditemukan di server ini.")
        entries = [Entry(path, len(content), blob_id(content)) for path, content in data.items()]
        found = blob_id("".join(f"{e.blob} {e.path}\n" for e in entries).encode())
        if commit not in (None, found):
            raise RepoError("Versi kode yang diminta tidak dikenal.")

        def fetch(wanted):
            self.ready()
            return {e.path: data[e.path] for e in wanted}
        return Snapshot(found, self.branch, entries, fetch, len(entries))


def open_source(ctx, project_id):
    """The connected repository of a project whose owner allowed reading its code."""
    def permitted():
        if ctx.settings.stopped:
            raise RepoError(STOPPED)
        with ctx.db.read() as db:
            project = db.execute("SELECT code_access FROM projects WHERE id=?", (project_id,)).fetchone()
            repo = db.execute("SELECT * FROM repos WHERE project_id=?", (project_id,)).fetchone()
        if project is None or repo is None:
            raise RepoError("Repository situs ini belum terhubung. Pemilik bisa menghubungkannya di pengaturan kode.")
        if project["code_access"] == "off":
            raise RepoError("Akses kode situs ini masih mati.")
        return repo

    def allowed():
        if tuple(permitted()) != tuple(repo):
            raise RepoError("Repository situs ini diganti, jadi pembacaan kode dihentikan.")
    repo = permitted()
    if repo["kind"] == "sample":
        source = Sample(ctx.settings, repo["branch"])
    elif repo["kind"] == "local":
        source = Local(ctx.settings, repo["name"], repo["branch"])
    elif ctx.github is None:
        raise RepoError("Server ini belum terhubung ke GitHub App.")
    else:
        source = ctx.github.source(repo["installation_id"], repo["repo_id"], repo["branch"])
    source.allowed = allowed
    return source

