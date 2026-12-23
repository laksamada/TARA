"""Run the full code analysis without the hub, for evaluation:

python -m tara.analysis.check --repo PATH --report FILE --route ROUTE --out FILE [--branch NAME] [--paid]

PATH is a Git repository on this computer. Only its committed files are read. FILE holds one report as JSON:
{"message": "...", "signals": {"page": "/x", "errors": [{"message", "stack"}], "requests": [{"method", "path", "status"}]},
 "traceback": "...", "instruction": "..."}. Everything except message is optional.
A route that costs money is refused without --paid. The stop switch and the server's daily budget apply here too.
"""
import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from tara.ai.models import ModelError, Models
from tara.core.db import Database
from tara.core.settings import Settings
from tara.core.text import mask, tidy
from tara.repo.base import RepoError
from tara.repo.sources import Local

from .evidence import gather
from .investigate import investigate

ROUTES = ("scripted", "local", "openrouter", "openrouter-tee", "tinfoil")


class Loose(BaseModel):
    # Recorded signals also carry times and browser details that this command does not need.
    model_config = ConfigDict(extra="ignore")


class PageError(Loose):
    message: str
    stack: str | None = None


class Request(Loose):
    method: str
    path: str
    status: int


class Signals(Loose):
    page: str | None = None
    errors: list[PageError] = []
    requests: list[Request] = []


class Report(Loose):
    message: str
    signals: Signals = Signals()
    traceback: str | None = None
    instruction: str = ""


def describe(result):
    """The result as JSON values, in the shapes of the hub contract where they exist."""
    common = {"verdict": result.verdict, "summary": result.summary, "confidence": result.confidence, "commit": result.commit,
              "branch": result.branch, "files_read": result.files_read, "citations": result.citations, "checked": result.checked,
              "skipped": [{"path": p, "reason": why} for p, why in result.skipped]}
    if result.patch is None:
        return {"outcome": "handoff"} | common
    return {"outcome": "proposal", "tested": False} | common | {
        "reason": result.reason, "tests": result.tests, "diff": result.patch.diff, "files": result.patch.files}


def main(argv=None, *, settings=None, out=print, models=None):
    parser = argparse.ArgumentParser(prog="python -m tara.analysis.check", description="Analyse one report against a local repository.")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--route", required=True, choices=ROUTES)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--branch", help="default: the branch that is checked out")
    parser.add_argument("--paid", action="store_true", help="allow a route that costs money and sends code to a provider")
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    # This command serves nobody, and the settings refuse open sign-up together with local repositories.
    settings = replace(settings or Settings.load(), local_repos=repo.parent, open_signup=False)
    models = models or Models(settings, None)
    route = models.route(args.route)
    if route.external and not args.paid:
        out(f"Refused: {route.processor} costs money and receives the code. Add --paid to allow it. Nothing was read or sent.")
        return 2
    if args.out.exists():
        out(f"Refused: {args.out} exists. Earlier results are kept, so choose a new name.")
        return 2
    try:
        report = Report.model_validate_json(args.report.read_bytes())
    except (OSError, ValidationError) as error:
        out(f"The report cannot be used ({type(error).__name__}).")
        return 1
    if models.db is None:
        models.db = Database(settings.database)
    calls = []

    def ask(task, system, data, schema):
        try:
            reply = models.run(route, project_id=None, task=task, system=system, data=data, schema=schema)
        except ModelError as error:
            if error.elapsed is not None:
                calls.append({"task": task, "error": f"{error.code}: {error.detail}", "seconds": round(error.elapsed, 1), "cost_usd": error.billed})
            raise
        calls.append({"task": task, "model": reply.model, "seconds": round(reply.elapsed, 1), "prompt_tokens": reply.prompt_tokens,
                      "completion_tokens": reply.completion_tokens, "cost_usd": reply.billed, "answer": reply.value.model_dump()})
        return reply
    evidence = gather([(mask(tidy(report.message))[0], None, report.signals.model_dump())], report.traceback, report.instruction)
    failure = None
    try:
        branch = args.branch or Local(settings, repo.name, "main").current_branch()
        result = describe(investigate(Local(settings, repo.name, branch), evidence, ask, out))
    except (RepoError, ModelError) as error:
        failure = f"{type(error).__name__}: {error}"
        result = {"outcome": "failed", "error": failure}
    # The calls are kept even after a failure, because they may have cost money.
    record = {"route": route.name, "processor": route.processor, "scripted": route.scripted, "result": result, "calls": calls}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    out(failure or f"{result['outcome']}: {result['verdict']}, saved to {args.out}")
    return 1 if failure else 0


if __name__ == "__main__":
    sys.exit(main())
