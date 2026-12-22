"""Build a new, allowlisted Railway upload directory with the tested static export."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

from backend.config import ROOT


def check_staged(dest):
    """Use only the staged application and temporary databases for the release tests."""
    names = {"PATH", "SYSTEMROOT", "USERPROFILE", "HOME", "TEMP", "TMP", "TMPDIR", "LANG"}
    env = {k: v for k, v in os.environ.items() if k.upper() in names}
    env["PYTHONPATH"] = str(dest.resolve())
    command = [sys.executable, "-s", "-P", "-B", "-X", "utf8", str(ROOT / "scripts/check_regression.py")]
    data = subprocess.check_output(command, cwd=dest, env=env, stderr=subprocess.PIPE)
    return json.loads(data)


def prepare(output=None):
    if output and output.exists():
        raise SystemExit("Choose a new path to preserve the previous release record.")
    release_root = ROOT / ".local" / "releases"
    release_root.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix="tara-", dir=release_root))
    sources = [ROOT / name for name in ("Dockerfile", "requirements.txt")]
    for mask in ("backend/__init__.py", "backend/gateway.py", "backend/store.py", "backend/config.py",
                 "backend/words.py", "shop/*.py", "shop/catalog.json", "shop/schema.sql", "storefront/out/**/*",
                 "tara/*.py", "workapps/*.py", "portal/dist/**/*"):
        sources.extend(sorted(p for p in ROOT.glob(mask) if p.is_file()))
    env = dotenv_values(ROOT / ".env")
    secrets = [(env.get(k) or "").encode() for k in ("OPENROUTER_API_KEY", "ELEVENLABS_API_KEY", "JIRA_API_TOKEN")]
    sha = hashlib.sha256()
    for source in sources:
        rel = source.relative_to(ROOT)
        if not source.resolve().is_relative_to(ROOT.resolve()) or any(v.startswith(".") for v in rel.parts):
            raise ValueError(f"Unexpected release file {rel}")
        raw = source.read_bytes()
        if (any(k and k in raw for k in secrets) or b"sk-or-v1-" in raw
                or source.suffix in {".db", ".pyc", ".sqlite", ".csv", ".map"}
                or (rel.parts[0] in {"storefront", "portal"} and any(key in raw for key in
                    (b"OPENROUTER_API_KEY", b"JIRA_API_TOKEN", b"ELEVENLABS_API_KEY")))):
            raise ValueError(f"Review release file {rel}")
        sha.update(rel.as_posix().encode()+b"\0"+raw)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    if not all((dest / f).is_file() for f in ("portal/dist/index.html", "tara/engine.py", "workapps/forms.py",
                                              "storefront/out/index.html", "storefront/out/images/sela.webp",
                                              "shop/main.py","shop/schema.sql","shop/catalog.json","backend/words.py")):
        raise RuntimeError("Build the storefront and check the runtime files")
    try:
        checks = check_staged(dest)
    except subprocess.CalledProcessError as exc:
        raise SystemExit("Release blocked by a failed regression test.\n" + exc.stderr.decode("utf-8", "replace")) from None
    if output:
        receipt = dict(files=len(sources), sha256=sha.hexdigest(), checks=checks)
        output.parent.mkdir(exist_ok=True, parents=True)
        with output.open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(f"Tested {checks['rows']} fresh CSV rows and {checks['forms']['distinct_submissions']} form submissions")
    print(f"Package {len(sources)} files, SHA-256 {sha.hexdigest()}")
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Record the tested release checksum and checks.")
    print(prepare(parser.parse_args().output))
