import json
import subprocess
import sys

import pytest

from tara.ai.base import CUT
from tara.ai.models import ModelError, Models
from tara.analysis import check
from tara.core.settings import ROOT, Settings
from tara.repo.sources import SAMPLE, Local

from .test_repo_helpers import git, make

REPORT = {"message": "Tekan Bayar tidak terjadi apa-apa, hubungi budi@contoh.id", "signals": {
    "page": "/", "browser": "Chrome", "errors": [{"message": "TypeError: Cannot read properties of undefined (reading 'percent')",
                                                  "stack": "at checkout (/src/checkout.js:5:55)", "at": "2026-12-23T00:00:00Z"}]}}


@pytest.fixture
def desk(tmp_path):
    files = {p.relative_to(SAMPLE).as_posix(): p.read_bytes().replace(b"\r\n", b"\n") for p in SAMPLE.rglob("*") if p.is_file()}
    commit = make(tmp_path / "toko", files, branch="utama")
    (tmp_path / "report.json").write_text(json.dumps(REPORT), encoding="utf-8")
    lines = []

    def run(*extra, route="scripted", report="report.json", name="hasil.json", models=None):
        code = check.main(["--repo", str(tmp_path / "toko"), "--report", str(tmp_path / report), "--route", route, "--out", str(tmp_path / name), *extra],
                          settings=Settings(tmp_path / "data"), out=lines.append, models=models)
        file = tmp_path / name
        return code, json.loads(file.read_text(encoding="utf-8")) if code != 2 and file.exists() else None
    run.lines, run.path, run.commit = lines, tmp_path, commit
    return run


def test_a_scripted_run_gives_an_applicable_diff(desk):
    code, record = desk()
    result = record["result"]
    assert code == 0 and record["scripted"] and (result["outcome"], result["tested"], result["branch"], result["commit"]) == (
        "proposal", False, "utama", desk.commit)
    git(desk.path / "toko", "apply", "--check", feed=result["diff"].encode())
    assert [c["task"] for c in record["calls"]] == ["select", "diagnosis"] and "Memeriksa kode" in desk.lines
    # An earlier result is never overwritten.
    assert desk()[0] == 2 and "Earlier results are kept" in desk.lines[-1]


@pytest.mark.parametrize("route", ["openrouter", "openrouter-tee", "tinfoil"])
def test_paid_routes_are_refused_before_anything_is_read(desk, route, monkeypatch):
    monkeypatch.setattr(check, "Local", None)
    monkeypatch.setattr(check, "Database", None)
    code, record = desk(route=route, report="missing.json")
    assert (code, record) == (2, None) and "--paid" in desk.lines[-1] and not (desk.path / "hasil.json").exists()


def test_failures_are_recorded(desk):
    code, record = desk("--branch", "hilang", name="a.json")
    assert code == 1 and record["result"]["outcome"] == "failed" and record["calls"] == []
    assert desk(report="missing.json", name="b.json") == (1, None)
    (desk.path / "bad.json").write_text('{"message": 5}')
    assert desk(report="bad.json", name="c.json") == (1, None)
    (desk.path / "data/STOP").touch()
    code, record = desk(name="d.json")
    assert code == 1 and "dihentikan" in record["result"]["error"]


def test_the_message_is_masked_and_paid_calls_survive_a_failure(desk):
    class Half(Models):
        def run(self, route, **given):
            assert "budi@contoh.id" not in json.dumps(given["data"])
            if given["task"] == "diagnosis":
                raise ModelError("unavailable")
            return super().run(route, **given)
    code, record = desk(models=Half(Settings(desk.path / "data"), None))
    assert code == 1 and record["result"] == {"outcome": "failed", "error": "ModelError: unavailable"} and len(record["calls"]) == 1


def test_a_call_cut_off_at_the_limit_is_recorded_with_its_cost(desk, monkeypatch):
    models = Models(Settings(desk.path / "data", cloud_route="scripted"), None)
    route = models.route("scripted")
    monkeypatch.setattr(models, "route", lambda name: route)
    send = route.send

    def cut(body, limits):
        raw = send(body, limits)
        if json.loads(body)["response_format"]["json_schema"]["name"] == "Diagnosis":
            raw["choices"][0]["finish_reason"], raw["usage"] = "length", {"cost": 0.0087}
        return raw
    monkeypatch.setattr(route, "send", cut)
    code, record = desk(models=models)
    assert code == 0 and record["result"]["verdict"] == "not_found"
    assert [c["task"] for c in record["calls"]] == ["select", "diagnosis"]
    assert record["calls"][1]["cost_usd"] == 0.0087 and record["calls"][1]["error"] == "invalid: " + CUT


def test_open_sign_up_does_not_reach_this_command(desk, monkeypatch):
    seen = []
    monkeypatch.setattr(check, "Local", lambda settings, *rest: seen.append(settings) or Local(settings, *rest))
    check.main(["--repo", str(desk.path / "toko"), "--report", str(desk.path / "report.json"), "--route", "scripted",
                "--out", str(desk.path / "x.json")], settings=Settings(desk.path / "data", open_signup=True), out=desk.lines.append)
    assert seen and not any(s.open_signup for s in seen)


def test_command_line():
    done = subprocess.run([sys.executable, "-m", "tara.analysis.check", "--help"], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0 and "--paid" in done.stdout
