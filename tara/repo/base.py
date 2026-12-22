"""One commit of one repository, however it is reached."""
import hashlib
from dataclasses import dataclass

from . import policy

FILE_BYTES = 200 * 1024
TREE_ENTRIES = 100_000
STOPPED = "Pembacaan kode sedang dihentikan oleh pengelola server."


class RepoError(Exception):
    """The message is a plain sentence for staff. It never holds a token, an address or file contents."""


@dataclass(frozen=True)
class Entry:
    path: str
    size: int
    blob: str


def blob_id(data):
    """The id Git gives these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


class Snapshot:
    """Regular files of one commit. `fetch(entries)` returns {path: bytes} and may leave files out.

    `bulk` is how many files a search may read here. Local objects are cheap, web requests are not.
    """
    def __init__(self, commit, branch, entries, fetch, bulk):
        if len(entries) > TREE_ENTRIES:
            raise RepoError("Repository ini terlalu besar untuk diperiksa Tara.")
        self.commit, self.branch, self.bulk = commit, branch, bulk
        self.blobs = {entry.path: entry.blob for entry in entries}
        self._files = {entry.path: entry for entry in sorted(entries, key=lambda e: e.path) if policy.readable(entry.path)}
        self.output = sum(policy.output(entry.path) for entry in entries)      # left out because of a folder name
        self._fetch = fetch

    def files(self):
        return list(self._files.values())

    def texts(self, paths):
        """Readable text files among `paths`. Binary, oversized and unknown files are left out."""
        wanted = [self._files[p] for p in dict.fromkeys(paths) if p in self._files and self._files[p].size <= FILE_BYTES]
        found = {}
        for path, data in (self._fetch(wanted) if wanted else {}).items():
            if len(data) > FILE_BYTES or b"\0" in data:
                continue
            try:
                found[path] = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
        return found

    def read(self, path):
        text = self.texts([path]).get(path)
        if text is None:
            raise RepoError("Berkas itu tidak bisa dibaca.")
        return text


class Source:
    """A branch of a connected repository. The STOP file is checked before every read.

    open_source sets `allowed`, which raises RepoError once the project no longer permits reading.
    """
    allowed = None

    def __init__(self, settings, branch):
        if not policy.branch_name(branch):
            raise RepoError("Nama cabang repository tidak sesuai.")
        self.settings, self.branch = settings, branch

    def ready(self):
        if self.settings.stopped:
            raise RepoError(STOPPED)
        if self.allowed:
            self.allowed()

    def snapshot(self, commit=None):
        raise NotImplementedError

    def blobs(self, paths):
        """The head commit and the present blob of each path, None when the file is gone."""
        head = self.snapshot()
        return head.commit, {path: head.blobs.get(path) for path in paths}
