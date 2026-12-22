"""Package the reviewed files without local data, credentials or generated dependencies."""

import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
APP = (
    "Dockerfile", "requirements.txt", "requirements-dev.txt", ".env.example", ".gitignore",
    ".dockerignore", ".railwayignore", "backend/*.py", "backend/profiles.json", "simulator/*.py",
    "simulator/schema.sql", "shop/*.py", "shop/schema.sql", "shop/catalog.json", "shop/CONTRACT.md",
    "tara/*.py", "workapps/*.py", "tests/*.py", "eval/*.csv", "eval/masking.json", "eval/tara-v3.json",
    "scripts/__init__.py", "scripts/check_tara.py", "scripts/check_regression.py", "scripts/capture_tara.py",
    "scripts/check_support.py", "scripts/capture_sela.py", "scripts/release.py", "scripts/check_prevention.py",
    "scripts/check_restart.py",
    "scripts/bundle.py",
    "scripts/handout_captures.py", "scripts/handouts.py", "scripts/narrate.py", "scripts/record_portal.py",
    "scripts/storefront/*.py", "launch/proof.js",
    "portal/src/*", "portal/index.html", "portal/check_ui.py", "portal/package*.json", "portal/tsconfig.json",
    "portal/vite.config.ts", "portal/.gitignore", "portal/QA.md",
    "storefront/app/*", "storefront/components/*", "storefront/lib/*", "storefront/public/images/*.webp",
    "storefront/package*.json", "storefront/tsconfig.json", "storefront/*.mjs", "storefront/.gitignore",
    "storefront/QA.md",
)
EXTRAS = (
    "*.md", "docs/*.md", "docs/requirements.txt", "output/pdf/*.pdf", "output/pdf/assets/*.png",
    "reports/tara-preflight.json", "reports/tara-railway.json", "reports/tara-mock.json", "reports/tara-live.json",
    "reports/tara-mock-r5.json", "reports/tara-live-r5.json",
    "reports/tara-railway-r5.json", "reports/tara-regression.json", "reports/tara-tests.json",
    "reports/sela-railway-r5.json", "reports/tara-release.json", "reports/tara-prevention.json",
    "reports/tara-restart/verification.json", "reports/tara-restart/laporan-[1-4].csv",
    "reports/tara-restart/laporan-[1-4].xlsx",
    "reports/sela-technical-openrouter-v3.json", "reports/sela-technical-*-r4.json", "reports/tara-video.json",
    "launch/*.py", "launch/*.js", "launch/*.md", "launch/index.html", "launch/hyperframes.json",
    "launch/assets/*.js", "launch/assets/fonts/*", "launch/captions/*.srt", "launch/captions/*.vtt",
    "launch/mix/*.wav", "launch/voice/*.mp3", "launch/voice/*.txt", "launch/voice/*.json",
    "launch/TARA-ID.mp4", "launch/TARA-EN.mp4", "launch/TARA-Portal.mp4", "launch/TARA-Cover.png",
    "reports/tara-portal-video.json", "skills/tara-animation/SKILL.md", "skills/tara-evaluation/SKILL.md",
)


def private_values():
    env = dotenv_values(ROOT / ".env")
    values = {env.get(k) for k in ("OPENROUTER_API_KEY", "ELEVENLABS_API_KEY", "JIRA_API_TOKEN", "JIRA_EMAIL")}
    for name in ("owner", "id", "en"):
        path = ROOT / ".local/sela-private" / f"{name}.json"
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8-sig"))
            values.update(record.get(k) for k in ("email", "password"))
    return {v.encode() for v in values if v}


def files(app_only=False):
    private = private_values()
    paths = {p for mask in APP + (() if app_only else EXTRAS) for p in ROOT.glob(mask)}
    for path in sorted(paths):
        rel = path.relative_to(ROOT)
        if (not path.is_file() or path.resolve() != path.absolute()
                or any(p in rel.parts for p in {".local", ".env", "node_modules", "var", "__pycache__"})
                or path.suffix.lower() in {".db", ".sqlite", ".log", ".pyc"}):
            raise ValueError(f"Review source path {path}")
        data = path.read_bytes()
        if any(key in data for key in private) or re.search(rb"sk-or-v1-[a-zA-Z0-9_-]{16,}", data):
            raise ValueError(f"Review private data in {rel}")
        yield rel.as_posix(), data


def package():
    dest = ROOT / "output/TARA-3.0.zip"
    dest.parent.mkdir(exist_ok=True)
    entries = {}
    temporary = dest.with_suffix(".zip.part")
    with ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=6) as out:
        for path, data in files():
            entries[path] = hashlib.sha256(data).hexdigest()
            out.writestr("tara/" + path, data)
        out.writestr("tara/SHA256SUMS.txt", "".join(f"{h}  {p}\n" for p, h in entries.items()))
    required = {"portal/index.html", "shop/main.py", "tara/engine.py", "storefront/app/page.tsx",
                "launch/TARA-ID.mp4", "launch/TARA-EN.mp4", "output/pdf/Arsitektur_Tara.pdf",
                "output/pdf/User_Guide.pdf", "output/pdf/Testing_Evaluation_Report.pdf",
                "reports/tara-railway-r5.json", "reports/tara-regression.json", "reports/tara-release.json",
                "reports/tara-prevention.json", "reports/tara-restart/verification.json",
                "launch/TARA-Portal.mp4", "launch/TARA-Cover.png", "reports/tara-portal-video.json",
                "skills/tara-animation/SKILL.md", "skills/tara-evaluation/SKILL.md"}
    if not required <= entries.keys():
        raise ValueError(f"Missing {required - entries.keys()}")
    with ZipFile(temporary) as archive:
        if archive.testzip():
            raise ValueError("Archive failed its integrity check")
        for name, expected in entries.items():
            if hashlib.sha256(archive.read("tara/" + name)).hexdigest() != expected:
                raise ValueError(f"Bad checksum for {name}")
    temporary.replace(dest)
    print(f"{len(entries)} reviewed files, {dest.stat().st_size} bytes")
    print(dest)
    print("SHA-256", hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--clean-copy", action="store_true")
    if parser.parse_args().clean_copy:
        scratch = ROOT / ".local"
        scratch.mkdir(exist_ok=True)
        copy = Path(tempfile.mkdtemp(prefix="clean-", dir=scratch))
        for name, data in files(app_only=True):
            output = copy / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        print(copy)
    else:
        package()
