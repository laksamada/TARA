import json
import logging
import threading

import pytest

from tara.ai.base import LIMITS, ModelError
from tara.ai.models import Models, leaks
from tara.ai.scripted import Scripted

from .test_ai_helpers import NOW, Fake, Hub, Small, answer


@pytest.fixture
def hub(tmp_path):
    return Hub(tmp_path)


def run(hub, route, data=None, project="p", task="triage", **extra):
    return hub.models.run(route, project_id=project, task=task, system="Reply with JSON.",
                          data=data or {"message": "halo"}, schema=Small, **extra)


def refused(hub, route, code, **extra):
    with pytest.raises(ModelError) as caught:
        run(hub, route, **extra)
    assert caught.value.code == code


def calls(hub):
    return hub.rows("SELECT * FROM calls ORDER BY id")


def test_reservation_follows_payload_and_is_settled(hub):
    fake = Fake({"word": "ya"})
    reply = run(hub, fake)
    (call,) = calls(hub)
    assert call["reserved"] == pytest.approx((len(fake.bodies[0]) * 0.10 + 700 * 0.80) / 1e6)
    assert (call["billed"], call["status"], call["day"], call["task"]) == (0.0001, "ok", "2027-01-15", "triage")
    assert (reply.value.word, reply.billed) == ("ya", 0.0001)


@pytest.mark.parametrize("usage", [{}, {"cost": None}, {"cost": -1}, {"cost": True}, {"cost": float("nan")}, {"cost": "0"}])
def test_unknown_cost_keeps_the_reservation(hub, usage):
    run(hub, Fake(answer({"word": "ya"}, "fake", usage=usage)))
    assert calls(hub)[0]["billed"] is None and calls(hub)[0]["reserved"] > 0


def test_reported_tokens_at_the_route_price_are_a_known_cost(hub):
    reply = run(hub, Fake(answer({"word": "ya"}, "fake")))
    assert calls(hub)[0]["billed"] == reply.billed == pytest.approx((120 * 0.10 + 30 * 0.80) / 1e6)
    run(hub, Fake(answer({"word": "ya"}, "fake", usage={"prompt_tokens": 120})))
    assert calls(hub)[1]["billed"] is None


def test_a_call_that_never_left_costs_nothing(hub):
    refused(hub, Fake(ModelError("unavailable", "ConnectError", sent=False)), "unavailable")
    assert (calls(hub)[0]["billed"], calls(hub)[0]["status"]) == (0, "unavailable")


@pytest.mark.parametrize("reply,code", [(ModelError("unavailable", "HTTP 500"), "unavailable"), (RuntimeError("x"), "unavailable"),
                                        ({"word": "ya", "more": 1}, "invalid")])
def test_failed_calls_are_recorded_and_keep_counting(hub, reply, code):
    refused(hub, Fake(reply), code)
    (call,) = calls(hub)
    assert call["status"] == code and (call["billed"] or call["reserved"]) > 0


def test_project_budget_does_not_affect_another_project(hub):
    hub.run("UPDATE projects SET budget=0.0001 WHERE id='p'")
    fake = Fake({"word": "ya"})
    refused(hub, fake, "budget")
    assert not fake.bodies and not calls(hub)
    assert run(hub, fake, project="q").value.word == "ya"


def test_server_budget_covers_all_projects_and_old_pending_rows(tmp_path):
    hub = Hub(tmp_path, budget=0.01)
    # A row left by a server that stopped in the middle of a call.
    hub.run("INSERT INTO calls(project_id,day,task,route,model,reserved,created) VALUES('q','2027-01-15','x','x','x',0.0099,1)")
    refused(hub, Fake({"word": "ya"}), "budget")
    refused(hub, Fake({"word": "ya"}), "budget", project=None)
    assert Models(hub.settings, hub.db, lambda: NOW).run(Scripted(), project_id="p", task="triage", system="",
                                                         data=TRIAGE, schema=Any).value
    hub.now += 86400        # A new day starts from zero.
    assert run(hub, Fake({"word": "ya"})).value.word == "ya"


TRIAGE = {"message": "halo", "errors": [], "failed_requests": [], "notes": [], "open_problems": [], "may_ask": False}


class Any(Small):
    model_config = {"extra": "allow"}
    word: str = ""

    @classmethod
    def model_validate_json(cls, *args, **kwargs):
        return cls()


def test_free_routes_cost_nothing_and_are_recorded(tmp_path):
    hub = Hub(tmp_path, budget=0)
    hub.models.run(Scripted(), project_id="p", task="triage", system="", data=TRIAGE, schema=Any)
    (call,) = calls(hub)
    assert (call["reserved"], call["billed"], call["route"], call["status"]) == (0, 0, "scripted", "ok")


def test_parallel_reservations_cannot_overspend(tmp_path):
    hub = Hub(tmp_path)
    hold = len(Fake({}).prepare("triage", "Reply with JSON.", {"message": "halo"}, Small, LIMITS["triage"])) * 0.1e-6 + 0.00056
    hub.run("UPDATE projects SET budget=?", hold * 3.5)
    results = []

    def attempt():
        try:
            run(hub, Fake(answer({"word": "ya"}, "fake", usage={})))
            results.append("ok")
        except ModelError as error:
            results.append(error.code)
    threads = [threading.Thread(target=attempt) for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["budget"] * 7 + ["ok"] * 3


def test_stop_switch_is_read_live(hub):
    fake = Fake({"word": "ya"})
    (hub.settings.data / "STOP").touch()
    refused(hub, fake, "stopped")
    (hub.settings.data / "STOP").unlink()
    assert run(hub, fake).value.word == "ya" and len(fake.bodies) == 1


def test_a_deleted_project_cannot_spend(hub):
    refused(hub, Fake({"word": "ya"}), "unavailable", project="gone")


def test_input_limit_counts_the_whole_request(hub):
    fake = Fake({"word": "ya"})
    refused(hub, fake, "too_long", data={"message": "a" * 24 * 1024})
    assert not fake.bodies and not calls(hub)
    run(hub, fake, data={"message": "a" * 100 * 1024}, task="diagnosis")
    refused(hub, fake, "too_long", data={"message": "a" * 180 * 1024}, task="diagnosis")


SECRETS = ["sk-or-v1-0123456789abcdef0123", 'password = "hunter2-long"', "DB_PASSWORD=hunter2xyz",
           '{"client_secret": "q8r7t6y5u4"}', '"api_key": "first second1"', "postgres://admin:s3cret@db.example/app",
           "-----BEGIN PRIVATE KEY-----"]


@pytest.mark.parametrize("secret", SECRETS)
@pytest.mark.parametrize("place", [lambda s: {"message": s}, lambda s: {"files": [{"path": "a", "text": "x = 1\n" + s + "\ny"}]},
                                   lambda s: {s: "x"}])
def test_a_secret_anywhere_stops_the_call(hub, secret, place):
    fake = Fake({"word": "ya"})
    refused(hub, fake, "secret", data=place(secret), task="diagnosis")
    assert not fake.bodies and not calls(hub)


def test_a_secret_late_in_a_minified_line_is_found(hub):
    for size in (2000, 2499, 2500, 4000):
        refused(hub, Fake({"word": "ya"}), "secret", data={"text": "var a=1;" * size + SECRETS[1]}, task="diagnosis")


def test_a_secret_split_into_key_and_value_is_found(hub):
    refused(hub, Fake({"word": "ya"}), "secret", data={"config": {"password": "hunter2xyz"}})


def test_ordinary_code_is_not_mistaken_for_a_secret():
    code = ('def login(email, password):\n    token = request.headers.get("x")\n    password=password\n'
            '    return check(password)\n')
    body = Fake({}).prepare("diagnosis", "s", {"files": [{"path": "auth.py", "text": code}]}, Small, LIMITS["diagnosis"])
    assert not leaks(body)


def test_settings_files_are_read_as_settings(hub):
    value = "kopi" + "Susu99Rahasia"
    text = f"a: 1\npassword: {value}"
    for entry in ({"path": "bayar.yml", "text": text}, {"path": "bayar.yml", "parts": [{"first_line": 1, "text": text}]},
                  {"path": "bayar.yml", "line": 2, "text": f"password: {value}", "why": "x"}):
        refused(hub, Fake({"word": "ya"}), "secret", data={"files": [entry]}, task="diagnosis")
    # The same words in source code are a reference to a variable.
    assert run(hub, Fake({"word": "ya"}), data={"files": [{"path": "a.py", "text": f"login(password={value})"}]}, task="diagnosis")


def test_broken_text_is_refused_before_sending(hub):
    refused(hub, Fake({"word": "ya"}), "invalid", data={"message": "\ud800"})


def test_routes_follow_the_settings(tmp_path):
    models = Hub(tmp_path / "a", triage_route="openrouter", cloud_route="tinfoil", openrouter_key="a", tinfoil_key="b").models
    assert (models.triage().name, models.code("cloud").name, models.code("local").name) == ("openrouter", "tinfoil", "local")
    assert Hub(tmp_path / "c", cloud_route="openrouter", openrouter_key="a").models.code("cloud").processor == "Modal melalui OpenRouter"
    off = Hub(tmp_path / "b").models
    for choose in (off.triage, lambda: off.code("cloud"), lambda: off.code("off"), lambda: models.code("off")):
        with pytest.raises(ModelError) as caught:
            choose()
        assert caught.value.code == "off"


def test_extra_scripted_answers_need_the_kit(tmp_path, monkeypatch):
    monkeypatch.setenv("TARA_SCRIPTS", str(tmp_path / "x"))
    assert len(Hub(tmp_path / "a", cloud_route="scripted").models.code("cloud").files) == 1
    assert len(Hub(tmp_path / "b", cloud_route="scripted", kit=True).models.code("cloud").files) == 2


def test_the_log_says_why_a_call_failed(hub, caplog):
    refused(hub, Fake(ModelError("unavailable", "HTTP 404, no allowed endpoint")), "unavailable")
    assert "failed (unavailable: HTTP 404, no allowed endpoint)" in caplog.text


@pytest.mark.parametrize("name", ["triage_route", "cloud_route"])
def test_an_openrouter_route_needs_its_key(tmp_path, name):
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        Hub(tmp_path, **{name: "openrouter"})


def test_nothing_private_is_logged(hub, caplog):
    caplog.set_level(logging.DEBUG)
    refused(hub, Fake(answer('{"word":"jawaban-rahasia"', "fake")), "invalid", data={"message": "laporan-rahasia"})
    with pytest.raises(ModelError) as caught:
        run(hub, Fake({"word": 7, "x": "jawaban-rahasia"}))
    text = caplog.text + str(caught.value) + caught.value.detail + json.dumps(calls(hub))
    assert "rahasia" not in text and "invalid" in caplog.text


def test_a_shorter_deadline_is_passed_on(hub):
    fake = Fake({"word": "ya"})
    run(hub, fake, seconds=12)
    assert fake.limits.seconds == 12
    run(hub, fake, seconds=500)
    assert fake.limits.seconds == 45


def test_the_kit_can_switch_scripted_answers_off(hub):
    route = Scripted()
    hub.models.down = True
    refused(hub, route, "unavailable")
    assert not calls(hub), "Nothing is reserved for a call that never starts"
    # The switch belongs to the kit. A real route does not know it.
    assert run(hub, Fake({"word": "ya"})).value.word == "ya"
