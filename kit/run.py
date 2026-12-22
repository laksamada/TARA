"""Starts the whole test kit in this console. Use kit/start.ps1, which prepares the tools first."""
import argparse
import os
import shutil
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

from kit.process import PORTS, SITES, KitError, Sites, remove  # noqa: E402
from kit.seed import seed  # noqa: E402
from tara.core.db import Database  # noqa: E402
from tara.core.settings import Settings  # noqa: E402
from tara.server import create_app  # noqa: E402

BASE = ROOT / "var" / "kit"
PORT = 8080


def busy(port):
    with socket.socket() as probe:
        probe.settimeout(.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def listeners():
    """localhost can mean either loopback address, and browsers try IPv6 first."""
    found = [socket.create_server(("127.0.0.1", PORT))]
    try:
        found.append(socket.create_server(("::1", PORT), family=socket.AF_INET6))
    except OSError:
        pass
    return found


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--reset", action="store_true", help="delete var/kit and start from the beginning")
    given = options.parse_args()
    if shutil.which("git") is None:
        raise KitError("Git belum terpasang. Pasang dari https://git-scm.com, lalu jalankan lagi.")
    taken = [port for port in (PORT, *PORTS.values()) if busy(port)]
    if taken:
        raise KitError(f"Port {', '.join(map(str, taken))} sedang dipakai. Tutup paket uji atau program lain yang memakainya.")
    if given.reset:
        remove(ROOT)
    # The kit never reads .env, so no real key or address can end up in it.
    os.environ["TARA_SCRIPTS"] = os.pathsep.join(str(ROOT / "kit" / "sites" / name) for name in ("toko", "kantor"))
    settings = Settings(BASE / "data", triage_route="scripted", cloud_route="scripted", local_repos=BASE / "repos", kit=True)
    sites = Sites(BASE)
    sites.prepare()
    seed(Database(settings.database), sites, settings, BASE / "accounts.txt")
    app = create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning", server_header=False))
    sockets = listeners()
    print(f"""
  Tara siap dipakai di komputer ini. Tekan Ctrl+C atau tutup jendela ini untuk berhenti.

  Hub petugas      {settings.hub_origin}
  Panel uji        {settings.hub_origin}/#/uji
  Akun             {BASE / 'accounts.txt'}
""" + "\n".join(f"  {site.name:<21}{sites.url(site)}   {site.note}" for site in SITES) + f"""

  Alamat publik    {settings.intake_origin}   Formulir dan halaman status pelapor
""", flush=True)
    server.run(sockets=sockets)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except KitError as error:
        sys.exit(f"\n  {error}\n")
    except KeyboardInterrupt:
        pass
