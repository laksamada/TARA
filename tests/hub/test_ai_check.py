import json
import os
import re
import shutil
import subprocess
import sys

import httpx
import pytest

from tara.ai import check
from tara.ai.remote import FLASH, OpenRouter, OpenRouterTee
from tara.core.settings import ROOT, Settings

from .test_ai_helpers import answer, choice, server

SCRIPT = ROOT / "scripts" / "local_model.ps1"
GOOD_FINDING = {"verdict": "fault", "line": 3, "reason": "The loop runs once too often."}


def run(args, tmp_path, transport=None, **settings):
    lines = []
    code = check.main(args, settings=Settings(data=tmp_path, **settings), out=lines.append, transport=transport)
    return code, "\n".join(lines)


def local(body):
    triage = body["response_format"]["json_schema"]["name"] == "Triage"
    return answer(choice("code") if triage else GOOD_FINDING, "qwen4-35b-a3b")


def test_local_check_reports_server_answers_and_speed(tmp_path):
    with server(local) as (url, seen):
        code, text = run(["local"], tmp_path, local_model_url=url)
    assert code == 0 and len(seen) == 2
    assert "leaves your network: no" in text and "US$0" in text
    assert "triage: the answer is the expected one" in text and "diagnosis: the answer is the expected one" in text
    assert "output tokens per second" in text


def test_local_check_explains_what_is_wrong(tmp_path):
    with server(local, models=("unsloth/other",)) as (url, seen):
        code, text = run(["local"], tmp_path, local_model_url=url)
        assert code == 1 and "--alias" in text and not seen
    code, text = run(["local"], tmp_path, local_model_url=url)
    assert code == 1 and "No model server" in text
    with server(answer("not json", "qwen4-35b-a3b")) as (url, _):
        code, text = run(["local"], tmp_path, local_model_url=url)
    assert code == 1 and "triage: FAILED (invalid" in text
    (tmp_path / "STOP").touch()
    with server(local) as (url, seen):
        code, text = run(["local"], tmp_path, local_model_url=url)
    assert code == 1 and "stopped" in text and not seen


def catalogue(route, price=("0.00000002", "0.0000001"), posts=None, **entry):
    kind = {"openrouter": OpenRouter, "openrouter-tee": OpenRouterTee}[route]
    listed = {"tag": kind.endpoint, "pricing": dict(zip(("prompt", "completion"), price)),
              "supported_parameters": ["response_format", "structured_outputs", "reasoning", "max_tokens"], **entry}

    def handle(request):
        if request.method == "POST":
            posts.append(json.loads(request.content))
            triage = posts[-1]["response_format"]["json_schema"]["name"] == "Triage"
            reply = choice("code") if triage else GOOD_FINDING
            return httpx.Response(200, json=answer(reply, kind.model, usage={"cost": 0.00002, "completion_tokens": 40}))
        assert "authorization" not in request.headers
        return httpx.Response(200, json={"data": {"endpoints": [listed]}})
    return httpx.MockTransport(handle)


@pytest.mark.parametrize("route,limit", [("openrouter", "US$1.00"), ("openrouter-tee", "US$1.45")])
def test_paid_routes_send_nothing_without_the_flag(tmp_path, route, limit):
    posts = []
    code, text = run([route], tmp_path / "data", catalogue(route, posts=posts), openrouter_key="k")
    assert code == 0 and not posts and limit in text and "OpenRouter" in text and "--paid" in text
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("route,calls", [("openrouter", 2), ("openrouter-tee", 1)])
def test_paid_flag_makes_one_recorded_call_per_task(tmp_path, route, calls):
    posts = []
    code, text = run([route, "--paid"], tmp_path, catalogue(route, posts=posts), openrouter_key="k")
    assert code == 0 and len(posts) == calls and text.count("US$0.000020") == calls
    code, text = run([route, "--paid"], tmp_path, catalogue(route, posts=posts), openrouter_key="k", budget=0)
    assert code == 1 and "budget" in text and len(posts) == calls
    code, text = run([route, "--paid"], tmp_path, catalogue(route, posts=posts))
    assert code == 1 and "key" in text and len(posts) == calls


@pytest.mark.parametrize("change,words", [({"tag": "other"}, "not listed"), ({"price": ("0.000001", "0.0000001")}, "above the limit"),
                                          ({"supported_parameters": ["max_tokens"]}, "every setting")])
def test_catalogue_changes_stop_the_check(tmp_path, change, words):
    code, text = run(["openrouter", "--paid"], tmp_path, catalogue("openrouter", posts=[], **change), openrouter_key="k")
    assert code == 1 and words in text


def test_tinfoil_check_names_the_missing_client(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "find_spec", lambda name: None)
    code, text = run(["tinfoil"], tmp_path, tinfoil_key="k")
    assert code == 1 and "requirements-code.txt" in text and "Enklave Tinfoil" in text


# --- the evaluation runner ----------------------------------------------------------------------------------------

def evaluate(*args):
    return subprocess.run([sys.executable, "eval/hub/run.py", *map(str, args)], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def test_reports_are_complete_and_consistent():
    data = json.loads((ROOT / "eval/hub/reports.json").read_text(encoding="utf-8"))
    reports = data["reports"]
    assert len(reports) == len({r["id"] for r in reports}) == len({r["message"] for r in reports}) == 60
    assert sum(r["lang"] == "id" for r in reports) == 40
    for report in reports:
        assert report["site"] in data["sites"] and set(report["expected"]) <= {"explain", "code", "it", "question"}
        assert not (report.get("fault") and "explain" in report["expected"])
        shown = json.dumps(report, ensure_ascii=False)
        assert all(shown.count(value) > 1 for value in report.get("planted", []))
    old = (ROOT / "eval/tara-v3.json").read_text(encoding="utf-8") + (ROOT / "eval/reporter-messages.csv").read_text(encoding="utf-8")
    from tara.ai.triage import SYSTEM
    assert not [r["id"] for r in reports if r["message"] in old or r["message"].lower() in SYSTEM.lower()]


def test_scripted_evaluation_writes_a_new_file_once(tmp_path):
    output = tmp_path / "result.json"
    done = evaluate("--limit", 5, "--output", output)
    assert done.returncode == 0, done.stderr
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["scripted"] and len(result["rows"]) == 5 and result["cost"]["billed_usd"] == 0
    assert {"accuracy", "unsafe_explanations", "leaked_values"} <= set(result["summary"])
    before = output.read_bytes()
    assert evaluate("--output", output).returncode == 2 and output.read_bytes() == before


def test_a_paid_evaluation_needs_a_flag_and_a_cap():
    for args in (["--route", "openrouter"], ["--route", "openrouter", "--paid"], ["--route", "openrouter", "--budget", "1"],
                 ["--route", "openrouter", "--paid", "--budget", "50"]):
        done = evaluate(*args)
        assert done.returncode == 2 and "--paid" in done.stderr


# --- the start script ---------------------------------------------------------------------------------------------

@pytest.fixture
def start(tmp_path):
    shell = shutil.which("powershell") if os.name == "nt" else None
    if not shell:
        pytest.skip("Windows PowerShell only")

    def go(*args, options="--lazy-mode --load-mode --reasoning x --offline", cached="", say="no\n"):
        fake = tmp_path / "llama-server.cmd"
        fake.write_text("@echo off\nif \"%1\"==\"--help\" (echo " + options + "& exit /b 0)\n"
                        "if \"%1\"==\"--cache-list\" (echo list " + cached + "& exit /b 0)\n"
                        "echo %*> \"" + str(tmp_path / "started.txt") + "\"\n")
        done = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Server", str(fake),
                               "-Port", "18231", *args], input=say, capture_output=True, text=True, timeout=60)
        started = tmp_path / "started.txt"
        return done, started.read_text() if started.exists() else None
    return go


def test_script_refuses_an_old_server(start):
    done, started = start(options="--load-mode")
    assert done.returncode == 1 and "too old" in done.stdout and started is None


def test_script_asks_before_downloading(start):
    done, started = start("-TriageOnly")
    text = " ".join(done.stdout.split())
    # A full disk or a small computer stops earlier, which is also a refusal to download.
    assert started is None
    if "STOP:" not in text:
        assert "30.9 GB" in text and "Nothing was downloaded" in text and done.returncode == 0
        assert ("-hf unsloth/Qwen4-35B-A3B-GGUF:UD-Q3_K_XL --alias qwen4-35b-a3b --host 127.0.0.1 --port 18231 --load-mode mmap "
                "--lazy-mode on -ot per_layer_token_embd=CPU --reasoning off") in text
        assert "--offline" not in text


def test_script_starts_a_downloaded_model_without_the_network(start):
    done, started = start(cached="unsloth/Qwen4-35B-A3B-GGUF:UD-Q3_K_XL")
    if "STOP:" not in done.stdout:
        assert "--host 127.0.0.1" in started and "--offline" in started and "--reasoning" not in started
        assert not re.search(r"0\.0\.0\.0", started)
