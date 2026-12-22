"""Shared set-up for repository tests. Holds no tests itself."""
import os
import subprocess

import pytest

from tara.core.settings import Settings


def git(folder, *args, feed=None):
    """The developer's own git: real config rules, but nothing from this computer's settings."""
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    done = subprocess.run(["git", "-c", "user.name=Budi", "-c", "user.email=budi@contoh.id", "-c", "commit.gpgsign=false", *args],
                          cwd=folder, input=feed, capture_output=True, env=env)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return done.stdout


def make(folder, files, branch="main"):
    """Commit exact bytes. Returns the commit id."""
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / ".git").exists():
        git(folder, "init", "-q", "-b", branch)
        git(folder, "config", "core.autocrlf", "false")
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    git(folder, "add", "-A", "-f")
    git(folder, "commit", "-q", "-m", "change")
    return git(folder, "rev-parse", "HEAD").decode().strip()


@pytest.fixture
def root(tmp_path):
    (tmp_path / "repos").mkdir()
    return tmp_path / "repos"


@pytest.fixture
def settings(tmp_path, root):
    (tmp_path / "data").mkdir()
    return Settings(tmp_path / "data", local_repos=root)
