"""The sample sites: a git repository for each, and a process that runs what is checked out there."""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORTS = {"a": 5101, "b": 5102, "c": 5103}


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    note: str
    repo: str       # folder under var/kit/repos
    file: str       # the file that contains the fault


SITES = (
    Site("a", "Toko Melati", "Tombol Bayar gagal untuk belanja Rp200.000 ke atas.", "toko", "toko/shipping.py"),
    Site("b", "Kantor Sejahtera", "Cuti tersimpan, tetapi buktinya gagal tampil untuk Ratna Dewi.", "kantor", "cuti/receipt.py"),
    Site("c", "Salinan Toko Melati", "Alamat ini sengaja tidak didaftarkan di Tara.", "toko", "toko/shipping.py"),
)


class KitError(Exception):
    """The message is shown in the test panel."""


def git(folder, *args, feed=None, check=True):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    done = subprocess.run(["git", "-c", "user.name=Kit Tara", "-c", "user.email=kit@contoh.test", "-c", "core.autocrlf=false",
                           "-c", "commit.gpgsign=false", *args], cwd=folder, input=feed, capture_output=True, env=env,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if check and done.returncode:
        raise KitError("Perintah git gagal: " + done.stderr.decode("utf-8", "replace").strip()[:300])
    return done.stdout.decode("utf-8", "replace") if check else done.returncode == 0


def make_repo(target, source):
    """Copy a site into its own repository. An existing one is kept, with everything done to it."""
    if (target / ".git").is_dir():
        return
    for file in sorted(source.rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts:
            path = target / file.relative_to(source)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(file.read_bytes().replace(b"\r\n", b"\n"))
    git(target, "init", "-q", "-b", "main")
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "Versi pertama")


class Sites:
    def __init__(self, base, ports=None):
        self.base, self.ports = Path(base), dict(ports or PORTS)
        self.children, self.lock = {}, threading.RLock()

    def prepare(self):
        for folder in ("tags", "logs"):
            (self.base / folder).mkdir(parents=True, exist_ok=True)
        for name in {site.repo for site in SITES}:
            make_repo(self.base / "repos" / name, HERE / "sites" / name / "repo")

    def url(self, site):
        # Not localhost: browsers share cookies between ports, and the staff session lives on localhost.
        return f"http://127.0.0.1:{self.ports[site.id]}"

    def tag(self, site):
        return self.base / "tags" / f"{site.id}.html"

    def running(self, site):
        child = self.children.get(site.id)
        return child is not None and child.poll() is None

    def start(self, site):
        env = {**{k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")},
               "PORT": str(self.ports[site.id]), "FOOTER_HTML": str(self.tag(site)), "PYTHONDONTWRITEBYTECODE": "1",
               "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        with self.lock, (self.base / "logs" / f"{site.id}.log").open("ab") as log:
            child = self.children[site.id] = subprocess.Popen(
                [sys.executable, str(HERE / "child.py")], cwd=self.base / "repos" / site.repo, env=env,
                stdin=subprocess.PIPE, stdout=log, stderr=log)
            for _ in range(200):
                with socket.socket() as probe:
                    if probe.connect_ex(("127.0.0.1", self.ports[site.id])) == 0:
                        return
                if child.poll() is not None:
                    break
                time.sleep(.05)
        raise KitError(f"{site.name} tidak bisa dijalankan. Lihat {self.base / 'logs' / (site.id + '.log')}.")

    def stop(self, site):
        with self.lock:
            child = self.children.pop(site.id, None)
            if child:
                child.stdin.close()
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(5)

    def start_all(self):
        self.prepare()
        for site in SITES:
            self.start(site)

    def stop_all(self):
        for site in SITES:
            self.stop(site)

    def history(self, repo):
        """(short commit, subject) pairs, newest first."""
        lines = git(self.base / "repos" / repo, "log", "--format=%h%x09%s", "-n", "200").splitlines()
        return [tuple(line.split("\t", 1)) for line in lines]

    def change(self, site):
        """A harmless commit in the faulty file, like a colleague working at the same time."""
        folder = self.base / "repos" / site.repo
        with self.lock:
            count = sum(subject.startswith("Tambah catatan") for _, subject in self.history(site.repo)) + 1
            path = folder / site.file
            path.write_bytes(path.read_bytes() + f"\n# Catatan tim {count}: berkas ini sudah dibaca ulang.\n".encode())
            git(folder, "commit", "-q", "-am", f"Tambah catatan {count}")
        self.restart(site.repo)

    def install(self, site, key, diff):
        """Apply an approved patch the way a developer would, then restart the sites that run this repository."""
        folder = self.base / "repos" / site.repo
        with self.lock:
            if not git(folder, "apply", "--check", "-", feed=diff.encode(), check=False):
                raise KitError("Patch ini tidak cocok lagi dengan kode situs. Cari penyebabnya sekali lagi.")
            git(folder, "apply", "-", feed=diff.encode())
            git(folder, "commit", "-q", "-am", f"Pasang {key}")
        self.restart(site.repo)

    def restart(self, repo):
        for site in SITES:
            if site.repo == repo:
                self.stop(site)
                self.start(site)


def remove(root):
    """Delete var/kit under the project folder, unless a link would lead the deletion somewhere else."""
    root = Path(root).resolve()
    base = root / "var" / "kit"
    if any(path.is_symlink() or path.is_junction() for path in (base.parent, base)) or base.resolve() != base:
        raise KitError(f"{base} mengarah ke folder lain, jadi tidak ada yang dihapus.")

    def writable(function, path, _):
        os.chmod(path, 0o700)       # Git marks its objects read-only, which Windows refuses to delete.
        function(path)
    if base.exists():
        shutil.rmtree(base, onexc=writable)
