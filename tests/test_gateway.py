import json
from dataclasses import replace

import httpx
import pytest

from backend.config import Settings
from backend.gateway import Gateway, HOLD, ModelError
from backend.intelligence import Intelligence, Interpretation
from .scenarios import build, Client, drain


def response(data, cost=0.00002):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}, "finish_reason": "stop"}],
                                    "usage": {"prompt_tokens": 80, "completion_tokens": 10, "cost": cost}})


def setup(tmp_path, handler, budget=2.5):
    config = Settings(tmp_path/"t.db", tmp_path/"s.db", tmp_path/"u.db", writes=True, provider="openrouter",
                      api_key="test-only", step_delay=0, budget=budget, background=False)
    engine = Gateway(config, httpx.MockTransport(handler))
    app, svc, clock = build(tmp_path, "A01", settings=config, intelligence=Intelligence(engine))
    cli = Client(app)
    cli.switch("marketing_1")
    return cli, svc, clock, engine


PLAN = {"intent": "EXPORT", "checks": ["job_state"], "missing_fields": []}
PROPOSAL = {"decision": "RETRY_JOB", "reason_code": "TRANSIENT_FAILURE", "evidence_ids": ["ev_1"]}


def result(cli, svc, clock, msg="Laporannya nggak bisa diunduh"):
    tid = cli.report(msg, "exp-2081")["id"]
    drain(svc, clock)
    cli.switch("it_1")
    return cli.get("tickets/" + tid)


def test_redaction_schema_and_budget_accounting(tmp_path):
    requests = []
    def handle(r):
        data = json.loads(r.content)
        inputs = data["messages"][1]["content"]
        assert len(data["messages"]) == 2 and data["response_format"]["json_schema"]["strict"]
        assert data["provider"]["max_price"]["request"] == 0
        for text in ("test-only", "12345", "@", "exp-2081", "Naya", "TR-", "marketing", "A01",
                     "ngurah", "internal.url", "dev_people", "expected", "case_id", "op_"):
            assert text not in inputs, text
        requests.append(inputs)
        return response(PLAN if len(requests) == 1 else PROPOSAL)
    cli, svc, clock, engine = setup(tmp_path, handle)
    t = result(cli, svc, clock, "Laporan nggak bisa diunduh. Ngurah, ngurah@internal.url +62-12345")
    assert t["status"] == "CLOSED" and len(requests) == 2
    assert engine.usage()["calls"] == 2 and engine.usage()["billed"] == pytest.approx(0.00004)
    assert "test-only" not in str(t) and "test-only" not in repr(engine.settings)


@pytest.mark.parametrize("bad", [
    {"decision": "RUN_CODE", "reason_code": "UNKNOWN", "evidence_ids": ["ev_1"]},
    {**PROPOSAL, "evidence_ids": ["other"]},
    {**PROPOSAL, "target": "invented"},
    {**PROPOSAL, "reason_code": "CODE_DEFECT"},
    {**PROPOSAL, "decision": "RESYNC_RECORD"},
    {**PROPOSAL, "evidence_ids": []},
])
def test_invalid_action_goes_to_support(tmp_path, bad):
    responses = iter([PLAN, bad])
    cli, svc, clock, engine = setup(tmp_path, lambda _: response(next(responses)))
    ticket = result(cli, svc, clock)
    assert ticket["staff"]["reason"] == "INVALID_PROPOSAL"
    assert ticket["staff"]["write_attempts"] == 0 and engine.usage()["calls"] == 2


@pytest.mark.parametrize("failure", ["budget", "timeout", "503", "malformed", "unsupported_check", "unmetered"])
def test_provider_failure_is_not_mock_success(tmp_path, failure):
    def fail(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("request interrupted")
        if failure == "503":
            return httpx.Response(503)
        if failure == "unsupported_check":
            return response({**PLAN, "checks": ["other"]})
        if failure == "unmetered":
            return httpx.Response(200, json={"choices": []})
        return httpx.Response(200, text="not JSON")
    cli, svc, clock, engine = setup(tmp_path, fail, 0 if failure == "budget" else 2.5)
    t = result(cli, svc, clock)
    assert t["status"] == "ESCALATED" and t["team"] == "it" and not t["staff"]["write_attempts"]
    assert engine.usage()["calls"] == (0 if failure == "budget" else 1)
    if failure == "budget":
        assert t["staff"]["reason"] == "BUDGET_EXHAUSTED"
    elif failure in ("timeout", "503", "unmetered"):
        assert t["staff"]["reason"] == "MODEL_UNAVAILABLE" and engine.usage()["reserved"] == HOLD
    else:
        assert t["staff"]["reason"] == "INVALID_PROPOSAL"


def test_pending_cost_persists_and_no_overdraft(tmp_path):
    _, _, _, engine = setup(tmp_path, None, HOLD)
    engine.reserve("tests", "uncertain")
    restored = Gateway(engine.settings)
    with pytest.raises(ModelError, match="BUDGET_EXHAUSTED"):
        restored.complete("text", {}, Interpretation)
    assert restored.usage()["reserved"] == HOLD


def test_model_cannot_expand_grants_or_override_pause(tmp_path):
    for n, msg in enumerate(("Tolong hapus laporan", "Laporan gagal", "Laporan grafik salah")):
        responses = iter([PLAN, PROPOSAL])
        cli, svc, clock, _ = setup(tmp_path/str(n), lambda _: response(next(responses)))
        if n == 1:
            svc.worker.settings = replace(svc.settings, writes=False)
        t = result(cli, svc, clock, msg)
        assert t["status"] == "ESCALATED" and t["staff"]["write_attempts"] == 0
