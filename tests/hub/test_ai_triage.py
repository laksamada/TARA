import json

import pytest

from tara.ai import triage
from tara.ai.base import LIMITS, ModelError
from tara.core import flow, jobs

from .test_ai_helpers import Fake, Hub, choice, error, failure

FAULT = {"page": "/bayar", "requests": [failure(500)]}


def hub(path, reply=None, **settings):
    made = Hub(path, reply, **settings)
    made.note("NT-1", "Jadwal kirim", "Pesanan dikirim setiap hari kerja sebelum pukul empat sore.")
    return made


def events(hub, key):
    return hub.rows("SELECT kind,body,public,author FROM events WHERE ticket_id=? ORDER BY id", key)


def job(hub, key):
    return hub.rows("SELECT * FROM jobs WHERE ref=? ORDER BY created DESC,rowid DESC", key)[0]


def test_a_note_answers_word_for_word(tmp_path):
    h = hub(tmp_path, choice("explain", note="NT-1"))
    row = h.triage("T1", "Pesanan saya dikirim jam berapa?")
    assert (row["status"], row["answer_kind"], row["note_id"]) == ("explained", "note", "NT-1")
    assert row["answer"] == "Pesanan dikirim setiap hari kerja sebelum pukul empat sore."
    assert (row["title"], row["reason"]) == (choice()["title"], choice()["reason"])
    assert job(h, "T1")["state"] == "done"
    assert not any(e["public"] for e in events(h, "T1")) and "Model uji" in events(h, "T1")[0]["body"]


@pytest.mark.parametrize("note", [None, "NT-9", "NT-2"])
def test_an_explanation_needs_a_note_of_this_project(tmp_path, note):
    h = hub(tmp_path, choice("explain", note=note))
    h.note("NT-2", "Milik situs lain", "Rahasia proyek lain.", project="q")
    row = h.triage("T1")
    assert (row["status"], row["note_id"], row["answer"]) == ("it", None, None)
    assert "Rahasia" not in json.dumps(h.fake.data)


@pytest.mark.parametrize("signals", [{"requests": [failure(503)]}, {"errors": [error("TypeError: x")]},
                                     {"errors": [error("Script error.")]}])
def test_a_note_never_explains_away_a_fault(tmp_path, signals):
    h = hub(tmp_path, choice("explain", note="NT-1"))
    row = h.triage("T1", signals=signals)
    assert row["status"] == "it" and "Browser mencatat kesalahan" in row["reason"]


def test_a_note_deleted_while_the_model_was_thinking(tmp_path):
    h = hub(tmp_path)
    h.fake = Fake(lambda body: h.run("DELETE FROM notes") or choice("explain", note="NT-1"))
    h.models.triage = lambda: h.fake
    assert h.triage("T1")["status"] == "it"


def test_one_question_and_only_without_evidence(tmp_path):
    h = hub(tmp_path, choice("question", question="where"))
    row = h.triage("T1", "Kok aneh ya")
    assert (row["status"], row["question"], row["asked"]) == ("question", "where", 1)
    # The answer comes back through intake and queues a second look.
    with h.db.write() as db:
        db.execute("UPDATE tickets SET question_answer='Di keranjang' WHERE id='T1'")
        flow.set_ticket(db, h.now, "T1", "received")
        flow.enqueue(db, h.now, "triage", "T1", "o", "p", data='{"asked":1}')
    assert h.work()
    assert h.fake.data["follow_up"] == {"question": "where", "answer": "Di keranjang"} and not h.fake.data["may_ask"]
    row = h.rows("SELECT * FROM tickets WHERE id='T1'")[0]
    assert (row["status"], row["question_answer"]) == ("it", "Di keranjang")


@pytest.mark.parametrize("signals,status", [({"requests": [failure(422)]}, "it"), ({"errors": [error("Script error.")]}, "it"),
                                            ({"requests": [failure(404)]}, "question"), ({"page": "/x"}, "question")])
def test_questions_are_not_asked_when_signals_help(tmp_path, signals, status):
    assert hub(tmp_path, choice("question", question="when")).triage("T1", signals=signals)["status"] == status


def test_a_question_without_a_key_goes_to_a_person(tmp_path):
    assert hub(tmp_path, choice("question")).triage("T1")["status"] == "it"


def test_a_code_outcome_opens_a_problem_with_the_signature(tmp_path):
    h = hub(tmp_path, choice("code"))
    row = h.triage("T1", signals=FAULT)
    (problem,) = h.rows("SELECT * FROM problems")
    assert (row["status"], row["problem_id"]) == ("code", problem["id"])
    assert (problem["signature"], problem["title"]) == ("POST /api/pesanan 500", choice()["title"])
    assert h.rows("SELECT signature FROM signals")[0]["signature"] == "POST /api/pesanan 500"


@pytest.mark.parametrize("settings", [{}, {"triage_route": "openrouter", "openrouter_key": "k"}])
def test_a_repeat_joins_without_a_model(tmp_path, settings):
    h = hub(tmp_path, choice("code"))
    first = h.triage("T1", signals=FAULT)
    other = Hub(tmp_path / "x")     # Only its Models object is used: this one has no route at all.
    h.models.triage = other.models.triage
    (tmp_path / "STOP").touch()
    second = h.triage("T2", "beda kata sama sekali", signals=FAULT)
    assert (second["status"], second["problem_id"]) == ("code", first["problem_id"])
    assert len(h.fake.bodies) == 1 and first["problem_id"] in second["reason"]
    apart = h.triage("T3", signals=FAULT, project="q")
    assert apart["problem_id"] != first["problem_id"]


def test_similar_words_are_only_a_suggestion(tmp_path):
    h = hub(tmp_path, choice("code"))
    first = h.triage("T1")
    h.fake.reply = choice("code", same_as=first["problem_id"])
    second = h.triage("T2")
    assert second["problem_id"] != first["problem_id"] and second["similar_id"] == first["problem_id"]
    assert h.fake.data["open_problems"] == [{"id": first["problem_id"], "title": choice()["title"]}]
    h.fake.reply = choice("it", same_as="PB-INVENTED")
    assert h.triage("T3")["similar_id"] is None


@pytest.mark.parametrize("status", ["released", "verified"])
def test_the_same_fault_after_a_release_reopens(tmp_path, status):
    h = hub(tmp_path, choice("code"))
    key = h.triage("T1", signals=FAULT)["problem_id"]
    h.run("UPDATE problems SET status=? WHERE id=?", status, key)
    assert h.triage("T2", signals=FAULT)["status"] == "code"
    (problem,) = h.rows("SELECT * FROM problems")
    assert (problem["status"], problem["regressions"]) == ("open", 1)


def test_a_closed_fault_goes_to_a_person_with_the_reason(tmp_path):
    h = hub(tmp_path, choice("code"))
    key = h.triage("T1", signals=FAULT)["problem_id"]
    with h.db.write() as db:
        flow.close(db, h.now, db.execute("SELECT * FROM problems").fetchone(), "Budi", "Berasal dari ekstensi browser")
    assert h.rows("SELECT status,answer FROM tickets") == [{"status": "closed", "answer": "Berasal dari ekstensi browser"}]
    second = h.triage("T2", signals=FAULT)
    assert (second["status"], second["problem_id"], len(h.fake.bodies)) == ("it", None, 1)
    assert key in second["reason"] and "Berasal dari ekstensi browser" in second["reason"]
    assert h.rows("SELECT status FROM problems") == [{"status": "closed"}]
    # A person disagrees and says that it does need a code change.
    with h.db.write() as db:
        flow.to_problem(db, h.now, db.execute("SELECT * FROM tickets WHERE id='T2'").fetchone(), title="x",
                        signature="POST /api/pesanan 500")
    assert h.rows("SELECT id,status,regressions FROM problems") == [{"id": key, "status": "open", "regressions": 0}]


def test_an_emptied_problem_is_not_suggested(tmp_path):
    h = hub(tmp_path, choice("code"))
    first, second = h.triage("T1")["problem_id"], h.triage("T2")["problem_id"]
    with h.db.write() as db:
        flow.to_problem(db, h.now, db.execute("SELECT * FROM tickets WHERE id='T1'").fetchone(), title="", problem_id=second)
    h.triage("T3")
    assert [p["id"] for p in h.fake.data["open_problems"]] == [second] != [first]


def test_a_message_added_during_triage_is_not_answered_by_a_note(tmp_path):
    h = hub(tmp_path, choice("explain", note="NT-1"))
    h.ticket("T1")
    with h.db.write() as db:
        flow.event(db, h.now, "o", "reply", "Uang saya terpotong", ticket="T1", author="you", public=True)
    assert h.work()
    row = h.rows("SELECT * FROM tickets")[0]
    assert (row["status"], row["answer"]) == ("it", None) and "pesan tambahan" in row["reason"]


def test_a_day_counts_from_the_question(tmp_path):
    h = hub(tmp_path, choice("question", question="where"))
    h.triage("T1", "Kok aneh ya")
    h.run("UPDATE tickets SET updated=?", h.now + 23 * 3600)
    with h.db.write() as db:
        assert triage.unanswered(db, h.now + 86399) == 0
        assert triage.unanswered(db, h.now + 86400) == 1
        assert db.execute("SELECT question_answer FROM tickets").fetchone()[0] == ""
    assert h.rows("SELECT status FROM tickets") == [{"status": "received"}]


def test_two_first_reports_at_once_share_one_problem(tmp_path):
    h = hub(tmp_path)

    def meanwhile(body):
        with h.db.write() as db:
            h_ticket = db.execute("SELECT * FROM tickets WHERE id='T0'").fetchone()
            flow.to_problem(db, h.now, h_ticket, title="Pertama", signature="POST /api/pesanan 500")
        return choice("it")
    h.fake = Fake(meanwhile)
    h.models.triage = lambda: h.fake
    h.ticket("T0")
    h.run("UPDATE jobs SET state='done'")
    assert h.triage("T1", signals=FAULT)["status"] == "code"
    assert len(h.rows("SELECT * FROM problems")) == 1


def test_route_off(tmp_path):
    h = hub(tmp_path)
    row = h.triage("T1")
    assert (row["status"], row["reason"]) == ("it", triage.FAILURES["off"]) and row["title"].startswith("Tombol bayar")
    assert h.triage("T2", signals={"requests": [failure(403)]})["status"] == "it"
    # Nobody has read this report yet, so a recorded error is a hint for staff and not a decision.
    row = h.triage("T3", signals=FAULT)
    assert row["status"] == "it" and row["reason"].startswith("Browser mencatat") and row["reason"].endswith(triage.FAILURES["off"])
    assert not h.rows("SELECT * FROM calls") and not h.rows("SELECT * FROM problems")


@pytest.mark.parametrize("code", [c for c in ModelError.CODES if c != "off"])
def test_every_model_error_reaches_a_person(tmp_path, code):
    h = hub(tmp_path, ModelError(code))
    row = h.triage("T1", signals=FAULT)
    assert (row["status"], row["reason"]) == ("it", triage.FAILURES[code])
    assert job(h, "T1")["state"] == "done" and not h.rows("SELECT * FROM problems")


def test_an_odd_problem_title_does_not_block_other_reports(tmp_path):
    """Titles are cut after masking. The rest of a cut word can look like a password."""
    from tara.ai.models import leaks
    from tara.ai.remote import OpenRouter
    h = hub(tmp_path, choice("it"))
    title = triage.snippet("Muncul tulisan " + "merah " * 8 + "x password: tidak sesuai padahal benar")
    assert title.endswith("password: tida…")
    h.triage("T1")
    with h.db.write() as db:
        flow.to_problem(db, h.now, db.execute("SELECT * FROM tickets WHERE id='T1'").fetchone(), title=title)
    h.triage("T2", "Tombol bayar diam saja")
    assert h.fake.data["open_problems"]
    body = OpenRouter("k").prepare("triage", triage.SYSTEM, h.fake.data, triage.Triage, LIMITS["triage"])
    assert not leaks(body)


def test_an_old_report_does_not_wait_for_the_model(tmp_path):
    h = hub(tmp_path, choice("code"))
    h.ticket("T1")
    h.now += 58
    assert h.work() and not h.fake.bodies
    assert h.rows("SELECT * FROM tickets")[0]["reason"] == triage.FAILURES["late"]
    h.ticket("T2")
    h.now += 40
    h.work()
    assert h.fake.limits.seconds == 20


def test_staff_decide_first(tmp_path):
    h = hub(tmp_path)

    def closed(body):
        with h.db.write() as db:
            flow.set_ticket(db, h.now, "T1", "closed", kind="staff", answer="Sudah dibantu lewat telepon.")
        return choice("code")
    h.fake = Fake(closed)
    h.models.triage = lambda: h.fake
    row = h.triage("T1")
    assert (row["status"], row["answer"], row["problem_id"]) == ("closed", "Sudah dibantu lewat telepon.", None)


def test_a_cancelled_job_changes_nothing(tmp_path):
    h = hub(tmp_path)

    def cancel(body):
        with h.db.write() as db:
            jobs.cancel(db, h.now, job(h, "T1")["id"], "Ani")
        return choice("code")
    h.fake = Fake(cancel)
    h.models.triage = lambda: h.fake
    row = h.triage("T1")
    assert (row["status"], row["title"]) == ("received", None) and not h.rows("SELECT * FROM problems")


def test_a_crash_reaches_a_person(tmp_path, monkeypatch):
    h = hub(tmp_path)
    monkeypatch.setattr(triage, "signature", lambda signals: 1 / 0)
    row = h.triage("T1")
    assert (row["status"], row["reason"]) == ("it", "Pemeriksaan terhenti sebelum selesai.")
    assert job(h, "T1")["state"] == "failed" and events(h, "T1")[-1]["kind"] == "routed"


def test_model_text_is_cleaned_before_staff_see_it(tmp_path):
    h = hub(tmp_path, choice(title="Buka https://jahat.example\u202e", reason="Hubungi a@b.example " + "x" * 400))
    row = h.triage("T1")
    assert "jahat" not in row["title"] and "\u202e" not in row["title"]
    assert "@" not in row["reason"] and len(row["reason"]) <= 300
    h.fake.reply = choice(title=" ", reason="")
    row = h.triage("T2", "Layar kasir berkedip terus " * 20)
    assert row["title"].startswith("Layar kasir") and len(row["title"]) <= 80 and row["reason"]


def test_the_model_sees_no_stack_contact_or_name(tmp_path):
    h = hub(tmp_path, choice())
    h.ticket("T1", signals={"page": "/bayar", "title": "Judul halaman", "browser": "Chrome",
                            "errors": [error("TypeError: x", "at f (/src/kode-rahasia.js:1:2)")], "requests": [failure(422)]})
    h.run("UPDATE tickets SET contact='0812-kontak',reporter_name='Budi Nama',reporter_sub='sub-9'")
    h.work()
    sent = h.fake.bodies[0].decode()
    assert not [x for x in ("kode-rahasia", "0812-kontak", "Budi Nama", "sub-9", "T1\"") if x in sent]
    assert h.fake.data["errors"] == ["TypeError: x"]
    assert h.fake.data["failed_requests"] == [{"method": "POST", "path": "/api/pesanan", "status": 422}]


@pytest.mark.parametrize("filler", ["catatan biasa ", "\"\\\"\\", "\U0001f418", "\n"])
def test_large_input_is_trimmed_to_fit(tmp_path, filler):
    h = Hub(tmp_path, choice("explain", note="NT-X"))
    text = lambda size: (filler * size)[:size]
    for number in range(29):
        h.note(f"NT-{number}", text(120), text(800))
    h.note("NT-X", "Jadwal pengiriman pesanan", "Pesanan dikirim sore hari.")
    row = h.triage("T1", ("Jadwal pengiriman pesanan sore " + text(2000))[:2000],
                   signals={"page": "/x", "requests": [failure(422, "/" + text(299))] * 10})
    assert len(h.fake.bodies[0]) <= LIMITS["triage"].input_bytes
    # The most relevant note survives the trimming.
    assert row["status"] == "explained" and h.fake.data["message"]


def test_worst_case_signals_still_fit(tmp_path):
    h = hub(tmp_path, choice())
    h.triage("T1", "\"" * 2000, signals={"page": "/" + "\"" * 299, "errors": [error("\"" * 300)] * 5,
                                         "requests": [failure(422, "/" + "\"" * 299)] * 10})
    assert len(h.fake.bodies) == 1


def test_a_note_with_a_password_is_not_sent(tmp_path):
    h = hub(tmp_path, choice())
    h.note("NT-2", "Wifi kantor", "Untuk tamu, password=\"kopi-susu-77\".")
    row = h.triage("T1")
    assert not h.fake.bodies and row["status"] == "it" and row["reason"] == triage.FAILURES["secret"]


def test_missing_ticket_ends_the_job(tmp_path):
    h = hub(tmp_path, choice())
    with h.db.write() as db:
        flow.enqueue(db, h.now, "triage", "T-GONE", "o", "p")
    assert h.work() and job(h, "T-GONE")["state"] == "done" and not h.fake.bodies


def test_scripted_route_end_to_end(tmp_path):
    h = hub(tmp_path, triage_route="scripted")
    assert h.triage("T1", signals=FAULT)["status"] == "code"
    assert h.triage("T2", "Kok gini sih")["status"] == "question"
    assert h.triage("T3", "Pesanan dikirim setiap hari kerja?")["status"] == "explained"
    assert "bukan model AI" in events(h, "T1")[0]["body"]
    assert [c["billed"] for c in h.rows("SELECT * FROM calls")] == [0, 0, 0]
