import asyncio
import json
import sys
import time
import types

import httpx
import pytest

from tara.ai.base import CUT, LIMITS, Limits, ModelError, strict_schema
from tara.ai.remote import FLASH, Local, OpenRouter, OpenRouterTee, Tinfoil
from tara.ai.scripted import Scripted
from tara.ai.triage import Triage

from .test_ai_helpers import Small, answer, server

DATA = {"message": "halo"}


def ask(route, task="triage", schema=Small, limits=None):
    return route.complete(task, "Reply with JSON.", DATA, schema, limits=limits or LIMITS[task])


def remote(kind, reply, seen=None, status=200):
    def handle(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=reply) if not isinstance(reply, bytes) else httpx.Response(status, content=reply)
    return kind("key-for-tests", httpx.MockTransport(handle))


def test_triage_request_pins_provider_privacy_and_price():
    seen = []
    reply = ask(remote(OpenRouter, answer({"word": "ya"}, FLASH, provider="Modal",
                                          usage={"prompt_tokens": 9, "completion_tokens": 2, "cost": 0.00001}), seen))
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert body["model"] == "deepseek/deepseek-v4.1-flash-1214"
    assert body["provider"] == {"only": ["modal"], "allow_fallbacks": False, "require_parameters": True,
                                "data_collection": "deny", "zdr": True,
                                "max_price": {"prompt": 0.25, "completion": 1.00, "request": 0}}
    assert (body["temperature"], body["reasoning"], body["max_tokens"]) == (0, {"enabled": False}, 700)
    assert body["response_format"]["json_schema"]["strict"] is True
    assert (reply.value.word, reply.billed, reply.processor) == ("ya", 0.00001, "Modal melalui OpenRouter")


def test_code_request_on_the_same_provider_thinks_first():
    seen = []
    ask(remote(OpenRouter, answer({"word": "ya"}, FLASH, provider="Modal"), seen), "diagnosis")
    body = json.loads(seen[0].content)
    assert (body["model"], body["provider"]["only"]) == (FLASH, ["modal"])
    assert (body["provider"]["zdr"], body["provider"]["data_collection"], body["provider"]["allow_fallbacks"]) == (True, "deny", False)
    assert body["reasoning"] == {"effort": "medium", "exclude": True} and "temperature" not in body


def test_code_request_uses_the_enclave_without_temperature():
    seen = []
    ask(remote(OpenRouterTee, answer({"word": "ya"}, FLASH + ":tee"), seen), "diagnosis")
    body = json.loads(seen[0].content)
    assert body["model"] == "deepseek/deepseek-v4.1-flash-1214:tee"
    assert body["provider"]["only"] == ["tinfoil"] and body["provider"]["zdr"] is True
    assert body["provider"]["max_price"] == {"prompt": 0.60, "completion": 1.45, "request": 0}
    assert body["reasoning"] == {"effort": "high", "exclude": True} and body["max_tokens"] == 16000
    assert "temperature" not in body


def test_schema_is_strict_at_every_level():
    class Inner(Small):
        note: str | None = None

    class Outer(Small):
        items: list[Inner]
    schema = strict_schema(Outer)
    for node in (schema, schema["$defs"]["Inner"]):
        assert node["additionalProperties"] is False and set(node["required"]) == set(node["properties"])
    assert "default" not in json.dumps(schema)


@pytest.mark.parametrize("reply,code", [
    (answer({"word": "ya"}, "other/model"), "invalid"),
    (answer({"word": "ya"}, FLASH + ":tee"), "invalid"),
    (answer({"word": "ya"}, FLASH, provider="Somebody"), "invalid"),
    (answer({"word": "ya"}, FLASH, provider="Relace"), "invalid"),
    (answer({"word": "ya", "more": 1}, FLASH), "invalid"),
    (answer({"word": 5}, FLASH), "invalid"),
    (answer('{"word":"y', FLASH), "invalid"),
    (answer("Tentu! {\"word\":\"ya\"}", FLASH), "invalid"),
    (answer(None, FLASH), "invalid"),
    ({**answer({"word": "ya"}, FLASH), "choices": []}, "invalid"),
    ({"model": FLASH}, "invalid"),
    ([], "invalid"),
    (b"<html>", "invalid"),
    (b"[" * 100_000, "invalid"),
    ({"error": {"message": "x"}}, "unavailable"),
    ({**answer({"word": "ya"}, FLASH), "choices": [{"finish_reason": "length", "message": {"content": '{"word":"ya"}'}}]},
     "invalid")])
def test_unusable_replies_become_one_error(reply, code):
    with pytest.raises(ModelError) as caught:
        ask(remote(OpenRouter, reply))
    assert caught.value.code == code


def test_an_answer_cut_off_at_the_limit_is_recognisable():
    reply = answer(None, FLASH)
    reply["choices"][0]["finish_reason"] = "length"
    with pytest.raises(ModelError) as caught:
        ask(remote(OpenRouter, reply), "diagnosis")
    assert (caught.value.code, caught.value.detail) == ("invalid", CUT)


@pytest.mark.parametrize("status", [302, 400, 402, 429, 500, 503])
def test_http_failures_and_redirects_are_unavailable(status):
    with pytest.raises(ModelError) as caught:
        ask(remote(OpenRouter, {}, status=status))
    assert (caught.value.code, caught.value.detail) == ("unavailable", f"HTTP {status}")


@pytest.mark.parametrize("kind", [OpenRouter, OpenRouterTee])
def test_a_provider_refused_by_the_account_points_to_the_setting(kind):
    with pytest.raises(ModelError) as caught:
        ask(remote(kind, {"error": {"message": "isi yang tidak boleh ikut"}}, status=404), "diagnosis")
    assert caught.value.code == "unavailable" and "openrouter.ai/settings/privacy" in caught.value.detail
    assert "isi yang" not in caught.value.detail


@pytest.mark.parametrize("kind,sent", [(httpx.ConnectError, False), (httpx.ConnectTimeout, False), (httpx.ReadTimeout, True), (httpx.ReadError, True)])
def test_connection_failure_is_unavailable(kind, sent):
    def refuse(request):
        raise kind("secret address in message")
    with pytest.raises(ModelError) as caught:
        ask(OpenRouter("k", httpx.MockTransport(refuse)))
    assert (caught.value.code, caught.value.detail, caught.value.sent) == ("unavailable", kind.__name__, sent)


def test_a_trickling_reply_meets_one_deadline():
    async def drip():
        while True:
            yield b" "
            await asyncio.sleep(0.02)
    route = OpenRouter("k", httpx.MockTransport(lambda request: httpx.Response(200, content=drip())))
    start = time.monotonic()
    with pytest.raises(ModelError) as caught:
        ask(route, limits=Limits(10_000, 10, 0.3))
    assert caught.value.code == "unavailable" and time.monotonic() - start < 3


def test_a_huge_reply_is_dropped():
    with pytest.raises(ModelError) as caught:
        ask(remote(OpenRouter, b" " * 2_000_001))
    assert caught.value.code == "invalid"


def test_local_route_talks_to_an_openai_compatible_server(monkeypatch):
    # A proxy in the environment must not see local traffic.
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    with server(answer({"word": "lokal"}, "qwen4-35b-a3b")) as (url, seen):
        route = Local(url, "qwen4-35b-a3b")
        assert ask(route).value.word == "lokal"
        ask(route, "diagnosis")
    first, second = (item["body"] for item in seen)
    assert seen[0]["path"] == "/v1/chat/completions" and "Authorization" not in seen[0]["headers"]
    assert first["chat_template_kwargs"] == {"enable_thinking": False} and first["temperature"] == 0
    assert "chat_template_kwargs" not in second and second["max_tokens"] == 16000
    assert first["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
    assert route.price == (0.0, 0.0) and route.external is False


def test_local_route_refuses_an_unexpected_model():
    with server(answer({"word": "x"}, "another-model")) as (url, _):
        with pytest.raises(ModelError) as caught:
            ask(Local(url, "qwen4-35b-a3b"))
    assert caught.value.code == "invalid"


def test_local_server_that_is_not_running():
    with server({}) as (url, _):
        pass
    with pytest.raises(ModelError) as caught:
        ask(Local(url, "qwen4-35b-a3b"))
    assert caught.value.code == "unavailable"


def tinfoil(monkeypatch, reply=None, error=None, seen=None):
    """Stands in for the SDK. create_async_client raises when the enclave cannot be verified."""
    class Client:
        def __init__(self):
            self.chat = types.SimpleNamespace(completions=self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def create(self, **body):
            seen.append(body)
            return types.SimpleNamespace(model_dump=lambda: reply)

    async def create_async_client(**options):
        if error:
            raise error
        seen.append(options)
        return Client()
    monkeypatch.setitem(sys.modules, "tinfoil", types.SimpleNamespace(create_async_client=create_async_client))


def test_tinfoil_uses_the_verified_client(monkeypatch):
    seen = []
    tinfoil(monkeypatch, answer({"word": "ya"}, "deepseek-v4-1-flash-1214"), seen=seen)
    assert ask(Tinfoil("tk"), "diagnosis").value.word == "ya"
    options, body = seen
    assert options == {"api_key": "tk", "max_retries": 0, "timeout": 240}
    assert body["model"] == "deepseek-v4-1-flash-1214" and body["max_tokens"] == 16000
    assert body["extra_body"] == {"chat_template_kwargs": {"thinking": True, "reasoning_effort": "high"}}


def test_tinfoil_never_falls_back(monkeypatch):
    sent = []
    monkeypatch.setattr(httpx.AsyncClient, "stream", lambda *a, **k: sent.append(1))
    monkeypatch.setitem(sys.modules, "tinfoil", None)       # import fails as if it was never installed
    with pytest.raises(ModelError) as caught:
        ask(Tinfoil("tk"), "diagnosis")
    assert caught.value.code == "unavailable" and "requirements-code.txt" in caught.value.detail and not caught.value.sent
    seen = []
    tinfoil(monkeypatch, error=RuntimeError("attestation of host x failed"), seen=seen)
    with pytest.raises(ModelError) as caught:
        ask(Tinfoil("tk"), "diagnosis")
    assert (caught.value.code, caught.value.detail) == ("unavailable", "RuntimeError") and caught.value.sent
    assert not sent and not seen


# --- scripted answers ---------------------------------------------------------------------------------------------

def report(**extra):
    return {"message": "Ini kenapa ya", "page": None, "errors": [], "failed_requests": [], "notes": [],
            "open_problems": [], "follow_up": None, "may_ask": True, **extra}


def scripted(data):
    reply = Scripted().complete("triage", "", data, Triage, limits=LIMITS["triage"])
    assert reply.scripted and "bukan model" in reply.processor
    return reply.value


def test_scripted_triage_rules():
    note = {"id": "NT-1", "title": "Struk belanja", "body": "Struk belanja dikirim lewat surel setelah kasir menutup transaksi."}
    assert scripted(report(errors=["TypeError: x"])).outcome == "code"
    assert scripted(report(failed_requests=[{"method": "GET", "path": "/", "status": 0}])).outcome == "code"
    assert scripted(report(failed_requests=[{"method": "GET", "path": "/", "status": 403}])).outcome == "question"
    explained = scripted(report(message="Struk belanja dari kasir dikirim ke mana", notes=[note]))
    assert (explained.outcome, explained.note) == ("explain", "NT-1")
    assert scripted(report()).question == "what_happened"
    assert scripted(report(may_ask=False)).outcome == "it"
    assert scripted(report(message="Minta tolong ubah nama pemilik akun toko saya", notes=[note])).outcome == "it"


def test_scripted_code_answers_come_from_files(tmp_path, monkeypatch):
    class Selection(Small):
        word: str = ""
        paths: list[str]

    class Diagnosis(Small):
        word: str = ""
        verdict: str
        citations: list[str]
    good = tmp_path / "answers.json"
    good.write_text(json.dumps([{"id": "a", "find": "x <= n", "select": ["src/a.js"],
                                 "diagnosis": {"word": "w", "verdict": "fix", "citations": ["c"]}}]))
    route = Scripted([good, tmp_path / "missing.json"])
    route.files = route.files[1:]       # Leave the sample shop out of this test.
    ask_code = lambda task, data, schema: route.complete(task, "", data, schema, limits=LIMITS[task]).value
    assert ask_code("select", {"files": ["src/a.js", "src/b.js"]}, Selection).paths == ["src/a.js"]
    assert ask_code("select", {"files": ["src/b.js"]}, Selection).paths == []
    assert ask_code("diagnosis", {"files": [{"text": "for (;x <= n;)"}]}, Diagnosis).verdict == "fix"
    assert ask_code("diagnosis", {"files": [{"text": "for (;x < n;)"}]}, Diagnosis).verdict == "not_found"
    good.write_text("{")
    with pytest.raises(ModelError) as caught:
        ask_code("select", {"files": []}, Selection)
    assert caught.value.code == "unavailable"
