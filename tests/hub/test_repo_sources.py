import os
import subprocess
from dataclasses import replace

import pytest

from tara.core.context import Context
from tara.core.db import Database
from tara.repo import sources
from tara.repo.base import Entry, RepoError, Snapshot, Source, blob_id
from tara.repo.sources import Local, Sample, open_source

from .test_repo_helpers import git, make, root, settings  # noqa: F401


def test_reads_one_commit_without_touching_the_work_tree(settings, root):
    first = make(root / "toko", {"src/a.js": "one\n", "café dua.js": "é\r\n", ".env": "A=1", "logo.png": b"\x89PNG", "blob.js": b"a\0b",
                                 "latin.js": b"\xe9\xff", "big.js": "x\n" * 150000})
    (root / "toko/src/a.js").write_text("uncommitted")
    before = sorted(p.as_posix() for p in (root / "toko").rglob("*"))
    snap = Local(settings, "toko", "main").snapshot()
    assert (snap.commit, snap.branch) == (first, "main")
    assert [e.path for e in snap.files()] == ["big.js", "blob.js", "café dua.js", "latin.js", "src/a.js"]
    assert snap.read("src/a.js") == "one\n" and snap.read("café dua.js") == "é\r\n"
    assert set(snap.texts([e.path for e in snap.files()] + [".env", "logo.png", "../x", "missing.js"])) == {"src/a.js", "café dua.js"}
    for path in (".env", "logo.png", "blob.js", "latin.js", "big.js", "missing.js", "../toko/src/a.js"):
        with pytest.raises(RepoError):
            snap.read(path)
    entry = next(e for e in snap.files() if e.path == "src/a.js")
    assert entry == Entry("src/a.js", 4, blob_id(b"one\n")) and git(root / "toko", "rev-parse", "HEAD:src/a.js").decode().strip() == entry.blob
    assert sorted(p.as_posix() for p in (root / "toko").rglob("*")) == before


def test_blobs_follow_the_branch(settings, root):
    first = make(root / "toko", {"a.js": "1\n", "b.js": "1\n"})
    source = Local(settings, "toko", "main")
    head, before = source.blobs(["a.js", "b.js", "c.js"])
    assert head == first and before["a.js"] == before["b.js"] == blob_id(b"1\n") and before["c.js"] is None
    (root / "toko/b.js").unlink()
    second = make(root / "toko", {"a.js": "2\n"})
    assert source.blobs(["a.js", "b.js"]) == (second, {"a.js": blob_id(b"2\n"), "b.js": None})
    assert source.snapshot(first).read("a.js") == "1\n" and source.snapshot().read("a.js") == "2\n"
    git(root / "toko", "branch", "lama", first)
    assert Local(settings, "toko", "lama").snapshot().commit == first


def test_links_and_submodules_are_left_out(settings, root):
    make(root / "toko", {"a.js": "x\n"})
    target = git(root / "toko", "hash-object", "-w", "--stdin", feed=b"../../secret").decode().strip()
    commit = git(root / "toko", "rev-parse", "HEAD").decode().strip()
    git(root / "toko", "update-index", "--add", "--cacheinfo", f"120000,{target},link.js", "--cacheinfo", f"160000,{commit},sub")
    git(root / "toko", "commit", "-q", "-m", "links")
    assert [e.path for e in Local(settings, "toko", "main").snapshot().files()] == ["a.js"]


def test_only_repositories_inside_the_allowed_folder(settings, root, tmp_path):
    make(tmp_path / "luar", {"a.js": "x\n"})
    make(root / "grup/toko", {"a.js": "x\n"})
    (root / "biasa").mkdir()
    assert Local(settings, "grup/toko", "main").snapshot().files()
    for name in ("../luar", str(tmp_path / "luar"), ".", "", "biasa", "missing", "grup", "a\0b", "grup/toko/../../../luar"):
        with pytest.raises(RepoError):
            Local(settings, name, "main").snapshot()
    with pytest.raises(RepoError):
        Local(replace(settings, local_repos=None), "grup/toko", "main").snapshot()
    # A junction on Windows and a link elsewhere are both resolved before use.
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "pintu"), str(tmp_path / "luar")], check=True, capture_output=True)
    else:
        (root / "pintu").symlink_to(tmp_path / "luar")
    with pytest.raises(RepoError):
        Local(settings, "pintu", "main").snapshot()


def test_refs_cannot_carry_options(settings, root):
    make(root / "toko", {"a.js": "x\n"})
    for branch in ("--all", "-x", "main^{tree}", "main:a.js", "a..b", "", "main\n", "@{u}"):
        with pytest.raises(RepoError):
            Local(settings, "toko", branch)
    with pytest.raises(RepoError):
        Local(settings, "toko", "tidak-ada").snapshot()
    for commit in ("HEAD", "main", "0" * 40, "-x", "a" * 39, blob_id(b"x\n")):
        with pytest.raises(RepoError):
            Local(settings, "toko", "main").snapshot(commit)


def test_repository_settings_run_nothing(settings, root, tmp_path, monkeypatch):
    repo = root / "toko"
    make(repo, {"a.js": "x\n", ".gitattributes": "* filter=evil diff=evil\n"})
    mark = tmp_path / "ran"
    command = f"echo x > '{mark.as_posix()}'"
    for name in ("core.fsmonitor", "core.pager", "pager.ls-tree", "filter.evil.smudge", "diff.evil.textconv", "core.sshCommand", "core.editor"):
        git(repo, "config", name, command)
    for hook in ("post-checkout", "reference-transaction", "post-index-change"):
        (repo / ".git/hooks").mkdir(exist_ok=True)
        (repo / ".git/hooks" / hook).write_text("#!/bin/sh\n" + command)
    # Variables that redirect git must not leak in from the server's own environment.
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nowhere"))
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.bare=broken'")
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", command)
    assert Local(settings, "toko", "main").snapshot().read("a.js") == "x\n"
    assert not mark.exists()


def test_missing_objects_are_not_fetched(settings, root, tmp_path):
    make(tmp_path / "asal", {"a.js": "x\n"})
    git(tmp_path / "asal", "config", "uploadpack.allowFilter", "true")
    git(root, "clone", "-q", "--no-checkout", "--filter=blob:none", (tmp_path / "asal").as_uri(), "toko")
    source = Local(settings, "toko", "main")
    try:
        assert source.snapshot().texts(["a.js"]) == {}
    except RepoError:
        pass        # ls-tree -l also needs the size, and may refuse for that reason.
    assert b"missing" in git(root / "toko", "-c", "remote.origin.url=/nowhere", "rev-list", "--objects", "--missing=print", "HEAD") or \
        b"?" in git(root / "toko", "rev-list", "--objects", "--missing=print", "HEAD")


def test_stop_file_ends_every_read(settings, root):
    make(root / "toko", {"a.js": "x\n"})
    for source in (Local(settings, "toko", "main"), Sample(settings, "main")):
        snap = source.snapshot()
        (settings.data / "STOP").touch()
        for read in (source.snapshot, lambda: source.blobs(["a.js"]), lambda: snap.texts([snap.files()[0].path])):
            with pytest.raises(RepoError, match="dihentikan"):
                read()
        (settings.data / "STOP").unlink()


def test_limits_and_missing_git(settings, root, monkeypatch):
    make(root / "toko", {"a.js": "x\n"})
    source = Local(settings, "toko", "main")
    with pytest.raises(RepoError, match="terlalu besar"):
        source.git("ls-tree", "-r", "HEAD", limit=10)
    with pytest.raises(RepoError):
        source.git("-c", "alias.slow=!sleep 2", "slow", seconds=0.5)     # Succeeds unless the timer stops it.
    with pytest.raises(RepoError, match="terlalu besar"):
        Snapshot("c", "main", [Entry("a", 1, "b")] * 100_001, None, 1)
    monkeypatch.setattr(sources.shutil, "which", lambda name: None)
    with pytest.raises(RepoError, match="Git belum terpasang"):
        source.snapshot()


@pytest.fixture
def ctx(settings):
    db = Database(settings.database)
    with db.write() as d:
        d.execute("INSERT INTO orgs VALUES('o','Org',1)")
        d.execute("INSERT INTO users VALUES('u','a@b.co','Ani',x'00',x'00',1)")
        d.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,code_access,created) VALUES('p','o','Toko','pk','u','cloud',1)")
    return Context(settings, db, open_source=open_source)


def connect(ctx, kind, name="toko", installation=None, repo=None):
    with ctx.db.write() as db:
        db.execute("INSERT OR REPLACE INTO repos VALUES('p',?,?,?,?,'main','u',1)", (kind, installation, repo, name))


def test_open_source_follows_the_project(ctx, root):
    make(root / "toko", {"a.js": "x\n"})
    with pytest.raises(RepoError, match="belum terhubung"):
        open_source(ctx, "p")
    connect(ctx, "local")
    assert open_source(ctx, "p").snapshot().read("a.js") == "x\n"
    connect(ctx, "sample")
    assert isinstance(open_source(ctx, "p"), Sample)
    connect(ctx, "github", "a/b", 5, 6)
    with pytest.raises(RepoError, match="GitHub App"):
        open_source(ctx, "p")
    asked, remote = [], Source(ctx.settings, "main")
    hub = replace(ctx, github=type("G", (), {"source": lambda self, *a: asked.append(a) or remote})())
    assert open_source(hub, "p") is remote and asked == [(5, 6, "main")]
    with pytest.raises(RepoError):
        open_source(ctx, "missing")
    with ctx.db.write() as db:
        db.execute("UPDATE projects SET code_access='off'")
    with pytest.raises(RepoError, match="masih mati"):
        open_source(ctx, "p")
    (ctx.settings.data / "STOP").touch()
    with pytest.raises(RepoError, match="dihentikan"):
        open_source(ctx, "p")


@pytest.mark.parametrize("change", ["UPDATE projects SET code_access='off'", "DELETE FROM repos", "UPDATE repos SET branch='dev'"])
def test_an_open_source_stops_when_permission_ends(ctx, root, change):
    make(root / "toko", {"a.js": "x\n"})
    connect(ctx, "local")
    source = open_source(ctx, "p")
    snap = source.snapshot()
    source.allowed()
    with ctx.db.write() as db:
        db.execute(change)
    for read in (source.allowed, source.ready, source.snapshot, lambda: snap.texts(["a.js"])):
        with pytest.raises(RepoError):
            read()


def test_objects_from_outside_the_allowed_folder_are_refused(settings, root, tmp_path):
    commit = make(tmp_path / "luar", {"rahasia.js": "x\n"})
    make(root / "toko", {"a.js": "x\n"})
    outside = (tmp_path / "luar/.git").as_posix()
    source = Local(settings, "toko", "main")
    (root / "toko/.git/commondir").write_text(outside)
    with pytest.raises(RepoError):
        source.snapshot()
    (root / "toko/.git/commondir").unlink()
    # A second repository inside the folder can lead outside as well.
    git(root, "clone", "-q", "--shared", "toko", "salinan")
    copy = Local(settings, "salinan", "main")
    assert copy.snapshot().read("a.js") == "x\n"
    (root / "toko/.git/refs/heads/main").write_text(commit + "\n")
    listed = root / "toko/.git/objects/info/alternates"
    # Git unquotes a quoted line, also with octal escapes.
    for line in (outside + "/objects", f'"{outside}/objects"', f'"{outside}/\\157bjects"'):
        listed.write_text(line + "\n")
        for read in (source, copy):
            with pytest.raises(RepoError, match="tempat yang diizinkan"):
                read.snapshot()


def test_linked_object_folders_are_refused(settings, root, tmp_path):
    commit = make(tmp_path / "luar", {"rahasia.js": "x\n"})
    make(root / "toko", {"a.js": "x\n"})
    objects = root / "toko/.git/objects"
    (root / "toko/.git/refs/heads/main").write_text(commit + "\n")
    for folder in (tmp_path / "luar/.git/objects").iterdir():
        if len(folder.name) == 2 and not (objects / folder.name).exists():
            if os.name == "nt":         # A junction needs no special right, a symlink does.
                subprocess.run(["cmd", "/c", "mklink", "/J", str(objects / folder.name), str(folder)], check=True, capture_output=True)
            else:
                (objects / folder.name).symlink_to(folder)
    with pytest.raises(RepoError, match="tempat yang diizinkan"):
        Local(settings, "toko", "main").snapshot()


def test_large_local_repository(settings, root):
    """20,000 committed files, written straight into Git so that the test itself stays quick."""
    repo = root / "besar"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    stream = [b"commit refs/heads/main\ncommitter B <b@b.id> 1 +0000\ndata 1\nx\n"]
    for n in range(20000):
        body = b"export const v%d = 1;\n" % n * 20
        stream.append(b"M 100644 inline src/d%d/m%d.js\ndata %d\n%s\n" % (n % 200, n, len(body), body))
    git(repo, "fast-import", "--quiet", feed=b"".join(stream))
    import time
    start = time.perf_counter()
    snap = Local(settings, "besar", "main").snapshot()
    files = [e.path for e in snap.files()]
    assert len(files) == 20000 and len(snap.texts(files[:snap.bulk])) == snap.bulk
    assert time.perf_counter() - start < 10


