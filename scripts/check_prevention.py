"""Test the release checks against deliberate regressions in temporary copies only."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from scripts.release import check_staged, prepare


CASES = (
    ("Misleading availability during export failure", "reports.py",
     'state = "failed"', 'state = "ready"',
     "AssertionError: The displayed availability hid a broken export"),
    ("Only larger exports revert to comma joining", "reports.py",
     "return quoted_csv([HEADER, *rows])",
     "return (plain_csv if len(rows) > 50 else quoted_csv)([HEADER, *rows])",
     "FileNotFoundError: CSV_ROW_MISMATCH"),
    ("New form submissions ignore the approved release", "forms.py",
     "detail, code, failure = render(release, record), 200, None",
     "detail, code, failure = render(OLD, record), 200, None",
     "AssertionError: New confirmation failed"),
)


def run():
    stage = prepare()
    findings = []
    for title, filename, old, regression, expected in CASES:
        with tempfile.TemporaryDirectory(prefix="tara-negative-") as temp:
            trial = shutil.copytree(stage, Path(temp) / "trial")
            source = trial / "workapps" / filename
            text = source.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError(f"Review the test placement for {title}")
            source.write_text(text.replace(old, regression), encoding="utf-8")
            try:
                check_staged(trial)
            except subprocess.CalledProcessError as exc:
                reason = exc.stderr.decode("utf-8", "replace").strip().splitlines()[-1]
                if reason != expected:
                    raise RuntimeError(f"Unexpected cause for {title}: {reason}") from exc
                findings.append(dict(case=title, rejected=True, reason=reason))
            else:
                raise AssertionError(f"The release checks missed a regression: {title}")
    return dict(scope="Temporary copies only. No uploads.", unchanged_package_passed=True, trials=findings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    path = parser.parse_args().output
    if path and path.exists():
        raise SystemExit("Choose a new path to preserve previous evidence.")
    result = json.dumps(run(), ensure_ascii=False, indent=2)
    if path:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("x", encoding="utf-8") as dest:
            dest.write(result+"\n")
    print(result)
