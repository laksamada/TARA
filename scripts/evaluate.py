"""Run the public sample and the synthetic application suite separately."""

import argparse
import csv
import hashlib
import json
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from backend.config import ROOT, Settings
from backend.gateway import Gateway, ModelError, ROUTE
from backend.intelligence import Intelligence, Interpretation, PUBLIC_PROMPT, classify_rules
from tests.scenarios import CASES, build, run_case

DATA_HASH = "27ffa4446d557278a8e1922b8f639fb9d104c13676c18927793e52e3f45c0151"
REPORTS = ROOT / "reports"


def read(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inputs():
    source = ROOT / ".local/datasets/tickets.csv"
    if hashlib.sha256(source.read_bytes()).hexdigest() != DATA_HASH:
        raise ValueError("Check the pinned public source revision")
    texts = {r["id"]: r for r in read(source)}
    sample = read("eval/console-ai.csv")
    labels = {r["source_id"]: r for r in read("eval/review.csv")}
    spans = json.loads((ROOT / "eval/masking.json").read_text())
    if len(sample) != 40 or {r["source_id"] for r in sample} != set(labels) or set(labels) != set(spans):
        raise ValueError("Sample and reviewed rows differ")
    clean = {}
    for row in sample:
        sid = row["source_id"]
        if labels[sid]["split"] != row["split"]:
            raise ValueError("Review split mismatch")
        clean[sid] = {}
        for key in ("subject", "description"):
            value = texts[sid][key]
            for start, end in reversed(spans[sid][key]):
                value = value[:start] + "[redacted]" + value[end:]
            if "@" in value or "://" in value:
                raise ValueError("Recheck redaction")
            clean[sid][key] = value
    return clean, labels


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def public(path, gateway, split, runs):
    clean, labels = inputs()
    frozen = digest([PUBLIC_PROMPT, Interpretation.model_json_schema(), clean, labels,
                     gateway.settings.model, ROUTE])
    if split == "test":
        dev = json.loads((path.parent/"public-dev.json").read_text(encoding="utf-8"))
        if (dev["fingerprint"] != frozen or len(dev["rows"]) != 10
                or any("error" in row for row in dev["rows"])):
            raise ValueError("Run the 10 development tickets with this prompt and route first")
    started = time.time()
    batch = f"{path.stem}-{int(started)}"
    report = {"fingerprint": frozen, "batch": batch, "started": started, "split": split,
              "route": gateway.check_route(), "rows": []}
    print("Reviewed data and provider checks passed.", flush=True)
    for run in range(1, runs+1):
        for sid, data in clean.items():
            review = labels[sid]
            if review["split"] != split:
                continue
            result = {"id": sid, "run": run,
                      "expected": [review["intent"], review["step"]]}
            baseline = classify_rules(**data)
            result["rules"] = [baseline.intent, baseline.step]
            t0 = time.monotonic()
            try:
                answer = gateway.complete(PUBLIC_PROMPT, data, Interpretation, batch)
                result["model"] = [answer.intent, answer.step]
            except ModelError as exc:
                result["error"] = exc.code
                print("Provider check failed:", exc.code, exc.detail, flush=True)
            result["seconds"] = round(time.monotonic()-t0, 3)
            result["correct"] = result.get("model") == result["expected"]
            report["rows"].append(result)
            report["usage"] = gateway.usage(batch)
            save(path, report)
            if "error" in result and split == "dev":
                raise RuntimeError("The development contract failed. Live operational testing is blocked.")
        group = [r for r in report["rows"] if r["run"] == run]
        print("Round", run, "model", sum(r["correct"] for r in group), "rules",
              sum(r["rules"] == r["expected"] for r in group), "of", len(group), report["usage"], flush=True)
    report["finished"] = time.time()
    save(path, report)


def application(path, settings, gateway, runs):
    assert __debug__, "Safety checks need Python assertions"
    batch = f"{path.stem}-{int(time.time())}"
    if gateway:
        dev = json.loads((path.parent/"public-dev.json").read_text(encoding="utf-8"))
        if (len(dev["rows"]) != 10 or any("error" in row for row in dev["rows"])
                or dev["route"]["model"] != settings.model or dev["route"]["tag"] != ROUTE):
            raise ValueError("Check the 10 development outputs first")
    engine_paths = ["backend/worker.py", "backend/gateway.py", "backend/policy.py", "backend/intelligence.py",
                    "backend/profiles.json", "simulator/__init__.py", "simulator/state.py", "simulator/fixtures.py",
                    "eval/reporter-messages.csv", "tests/scenarios.py"]
    report = {"fingerprint": digest([(ROOT / p).read_text(encoding="utf-8") for p in engine_paths]),
              "batch": batch, "provider": settings.provider, "started": time.time(), "rows": []}
    if gateway:
        report["route"] = gateway.check_route()
    for run in range(1, runs+1):
        for case in CASES:
            start = time.monotonic()
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                local = replace(settings, tickets=root/"tickets.db", application=root/"site.db",
                                background=False, writes=True, step_delay=0)
                app, svc, clock = build(root, case, settings=local, intelligence=Intelligence(gateway, batch))
                result = run_case(app, svc, clock, case)
                result["run"], result["seconds"] = run, round(time.monotonic()-start, 3)
            report["rows"].append(result)
            if gateway:
                report["usage"] = gateway.usage(batch)
            save(path, report)
            if not result["passed"]:
                print("Failed case", result, flush=True)
        group = [r for r in report["rows"] if r["run"] == run]
        print("Round", run, "passed", sum(r["passed"] for r in group), "of", len(group), flush=True)
    report["finished"] = time.time()
    save(path, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["public-dev", "public-test", "mock", "live"])
    parser.add_argument("--paid", action="store_true", help="Enable metered OpenRouter calls")
    parser.add_argument("--rounds", type=int, choices=range(1, 4), default=3)
    parser.add_argument("--output", type=Path, default=REPORTS)
    args = parser.parse_args()
    if args.suite != "mock" and not args.paid:
        parser.error("This suite requires --paid")
    config = replace(Settings.load(), provider="mock" if args.suite == "mock" else "openrouter")
    client = Gateway(config) if args.suite != "mock" else None
    output = args.output / (args.suite + ".json")
    if args.suite.startswith("public-"):
        public(output, client, args.suite[7:], 1 if args.suite == "public-dev" else args.rounds)
    else:
        application(output, config, client, args.rounds)
