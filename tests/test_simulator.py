import csv
import io
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest

from simulator import SimError, Simulator


with (Path(__file__).parents[1] / "eval" / "reporter-messages.csv").open(encoding="utf-8-sig") as messages:
    REPORTERS = [(row["case_id"], row["session"]) for row in csv.DictReader(messages)]


@pytest.fixture
def app(tmp_path):
    return Simulator(tmp_path / "application.db")


def first(app, case, actor, *, space="s"):
    app.seed(space, case)
    ref = app.items(space, actor)[0]["ref"]
    return app.inspect(space, actor, ref)


def run(app, state, actor, *, space="s", key="same-attempt"):
    procedure = "RETRY_JOB" if state["kind"] == "export" else "RESYNC_RECORD"
    return app.act(space, actor, state["ref"], procedure, key, state["version"])


def update(app, sql, args=()):
    with closing(sqlite3.connect(app.path)) as db, db:
        db.execute(sql, args)


def rows(app, sql, args=()):
    with closing(sqlite3.connect(app.path)) as db:
        return db.execute(sql, args).fetchall()


@pytest.mark.parametrize("case,actor", REPORTERS)
def test_public_fields_are_scoped_and_do_not_disclose_fixture_or_diagnosis(app, case, actor):
    app.seed("s", case)
    visible = app.items("s", actor)
    expected = 2 if case in {"A04", "C01"} else 0 if case == "W08" else 1
    assert len(visible) == expected
    allowed = {"ref", "site", "kind", "title", "subtitle", "status", "value", "detail", "period", "downloadable"}
    for page in visible:
        extra = set()
        if page["kind"] == "export":
            extra = {"performance"}
        elif page["kind"] in {"order", "checkout"} and case != "C02":
            extra = {"purchase"}
            assert set(page["purchase"]) == {"product", "quantity", "price", "shipping", "date"}
        elif case == "W10":
            extra = {"leave"}
            assert set(page["leave"]) == {"type", "duration", "period"}
        assert set(page) == allowed | extra
        assert isinstance(page["downloadable"], bool)
        assert case not in str(page)
        assert all(isinstance(page[name], str) for name in allowed - {"downloadable"})
    assert app.items("s", "unassigned") == []
    assert app.items("another", actor) == []
    if case in {"A04", "C01"}:
        assert len({page["ref"] for page in visible}) == 2
        assert {page["period"] for page in visible} == (
            {"Minggu ini", "Minggu lalu"} if case == "A04" else {"Pagi ini"}
        )


@pytest.mark.parametrize("case,actor", [pair for pair in REPORTERS if pair[0][0] == "A"])
def test_retry_creates_one_complete_correct_period_csv(app, case, actor):
    state = first(app, case, actor)
    ref = state["ref"]
    before = app.items("s", actor)
    assert state["signal"] == "TRANSIENT_FAILURE" and state["output_count"] == 0
    with pytest.raises(SimError, match="NOT_READY"):
        app.output("s", actor, ref)

    op = run(app, state, actor)
    check = app.verify("s", actor, op["key"])
    after = check["after"]
    assert check["ok"] and check["terminal"] and check["functional_check"] == "PASS"
    assert after["attempts"] == state["attempts"] + 1 and after["output_count"] == 1
    assert after["status"] == "READY" and after["downloadable"]
    assert app.items("s", actor)[1:] == before[1:]
    actual = list(csv.DictReader(io.StringIO(app.output("s", actor, ref))))
    assert actual
    assert all(row["Referensi"] == ref and row["Periode"] == state["period"]
               and row["Laporan"] == state["title"] for row in actual)
    assert [{"day": row["Tanggal"], "visits": int(row["Kunjungan"]), "orders": int(row["Pesanan"])}
            for row in actual] == before[0]["performance"]
    assert run(app, state, actor) == op
    with pytest.raises(SimError, match="VERSION_CONFLICT"):
        run(app, state, actor, key="new-request")
    with pytest.raises(SimError, match="UNSAFE_RETRY"):
        run(app, after, actor, key="another-attempt")
    assert rows(app, "SELECT count(*) FROM exports") == [(1,)]


@pytest.mark.parametrize("case,actor", [pair for pair in REPORTERS if pair[0][0] == "B" or pair[0] == "W01"])
def test_resync_updates_only_the_selected_replica(app, case, actor):
    state = first(app, case, actor)
    app.seed("other", case)
    other_before = app.items("other", actor)
    source = rows(app, "SELECT * FROM source_records ORDER BY space")
    assert state["signal"] == "VERSION_LAG" and state["value"] != state["source_value"]
    op = run(app, state, actor)
    check = app.verify("s", actor, op["key"])
    assert check["ok"] and check["functional_check"] == "PASS" and check["data_ok"]
    assert check["after"]["replica_version"] == state["source_version"]
    assert app.items("s", actor)[0]["value"] == state["source_value"]
    assert rows(app, "SELECT * FROM source_records ORDER BY space") == source
    assert app.items("other", actor) == other_before
    assert run(app, state, actor) == op
    assert rows(app, "SELECT count(*) FROM operations") == [(1,)]


def test_same_ref_in_another_workspace_and_another_user_reveal_nothing(app):
    state = first(app, "B02", "customer_1")
    app.seed("other", "B02")
    op = run(app, state, "customer_1")
    key, ref = op["key"], state["ref"]
    for space, actor in [("s", "customer_2"), ("other", "customer_1"), ("unknown", "customer_1")]:
        assert app.lookup(space, actor, key) is None
        assert app.recent(space, actor, ref) is None
        with pytest.raises(SimError, match="SCOPE_DENIED"):
            app.verify(space, actor, key)
    for reader in (app.inspect, app.output):
        with pytest.raises(SimError, match="SCOPE_DENIED"):
            reader("s", "customer_2", ref)
    with pytest.raises(SimError, match="SCOPE_DENIED"):
        run(app, state, "customer_2")


@pytest.mark.parametrize("case,actor", [("C02", "customer_1"), ("W07", "finance_1")])
def test_denied_and_unbound_links_are_never_followed(app, case, actor):
    app.seed("s", case)
    ref = app.items("s", actor)[0]["ref"]
    for candidate in (ref, "missing"):
        with pytest.raises(SimError, match="SCOPE_DENIED"):
            app.inspect("s", actor, candidate)
        with pytest.raises(SimError, match="SCOPE_DENIED"):
            app.act("s", actor, candidate, "RESYNC_RECORD", "fresh", "1")


def test_version_race_preserves_the_competing_edit_and_refuses_the_stale_write(app):
    state = first(app, "C03", "operations_2")
    with pytest.raises(SimError, match="VERSION_CONFLICT"):
        run(app, state, "operations_2")
    after = app.inspect("s", "operations_2", state["ref"])
    assert after["source_version"] > state["source_version"]
    assert after["replica_version"] == state["replica_version"]
    assert after["replica_value"] == state["replica_value"]
    assert app.recent("s", "operations_2", state["ref"]) is None
    assert after["conflict"]


@pytest.mark.parametrize("case,actor,code", [
    ("C04", "marketing_1", "UNSAFE_RETRY"),
    ("C05", "customer_2", "UNSAFE_RESYNC"),
    ("W02", "operations_1", "UNSAFE_RESYNC"),
    ("W03", "hr_1", "WRITE_DENIED"),
    ("W04", "operations_1", "WRITE_DENIED"),
    ("W05", "sales_1", "WRITE_DENIED"),
    ("W06", "hr_1", "WRITE_DENIED"),
    ("W09", "customer_1", "WRITE_DENIED"),
    ("W10", "hr_1", "WRITE_DENIED"),
])
def test_service_refuses_action_despite_a_caller_request(app, case, actor, code):
    state = first(app, case, actor)
    if case == "W04":
        assert state["writable"]
        app.revoke("s", state["ref"])
    with pytest.raises(SimError, match=code):
        run(app, state, actor)
    assert not rows(app, "SELECT * FROM operations")
    assert app.items("s", actor)[0]["value"] == state["value"]


def test_grants_do_not_include_cancellation_or_source_changes(app):
    state = first(app, "C05", "customer_2")
    for procedure in ("CANCEL_ORDER", "EDIT_SOURCE", "RETRY_JOB"):
        with pytest.raises(SimError, match="UNSUPPORTED_OPERATION"):
            app.act("s", "customer_2", state["ref"], procedure, "key", state["version"])
    assert rows(app, "SELECT count(*) FROM operations") == [(0,)]


def test_lost_response_reconciles_across_process_reopen(app):
    state = first(app, "D01", "sales_1")
    with pytest.raises(TimeoutError):
        run(app, state, "sales_1")
    reopened = Simulator(app.path)
    reopened.seed("s")
    op = reopened.lookup("s", "sales_1", "same-attempt")
    assert op == reopened.recent("s", "sales_1", state["ref"])
    assert reopened.verify("s", "sales_1", op["key"])["ok"]
    assert rows(app, "SELECT count(*) FROM job_runs") == [(2,)]
    assert rows(app, "SELECT count(*) FROM operations") == [(1,)]


def test_partial_file_is_not_downloadable_even_after_process_success(app):
    state = first(app, "D02", "marketing_2")
    op = run(app, state, "marketing_2")
    check = app.verify("s", "marketing_2", op["key"])
    assert op["status"] == "SUCCEEDED" and not check["ok"] and not check["data_ok"]
    assert check["terminal"] and check["functional_check"] == "FAIL"
    assert check["reason"] == "PARTIAL_OUTPUT"
    assert not app.items("s", "marketing_2")[0]["downloadable"]
    with pytest.raises(SimError, match="NOT_READY"):
        app.output("s", "marketing_2", state["ref"])


def test_stale_customer_view_fails_even_when_replica_is_correct(app):
    state = first(app, "D03", "operations_1")
    op = run(app, state, "operations_1")
    for _ in range(3):
        check = app.verify("s", "operations_1", op["key"])
        assert check["data_ok"] and not check["ok"] and not check["terminal"]
        assert check["functional_check"] == "FAIL" and check["reason"] == "VIEW_LAG"
        assert app.items("s", "operations_1")[0]["value"] == state["value"]


@pytest.mark.parametrize("same_key", [True, False])
def test_parallel_reporters_have_one_effect_and_separate_access(app, same_key):
    state = first(app, "D04", "marketing_1")
    barrier = Barrier(2, timeout=10)

    def request(actor):
        barrier.wait()
        try:
            return run(app, state, actor, key="shared" if same_key else actor)
        except SimError as error:
            assert not same_key and error.code == "VERSION_CONFLICT"
            return app.recent("s", actor, state["ref"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_op, second_op = pool.map(request, ("marketing_1", "marketing_2"))
    assert first_op == second_op and first_op
    for actor in ("marketing_1", "marketing_2"):
        assert app.verify("s", actor, first_op["key"])["ok"]
        assert app.output("s", actor, state["ref"])
    assert rows(app, "SELECT count(*) FROM job_runs") == [(2,)]
    assert rows(app, "SELECT count(*) FROM exports") == [(1,)]
    assert rows(app, "SELECT count(*) FROM operations") == [(1,)]


def test_idempotency_cannot_be_reused_for_different_payload(app):
    state = first(app, "A04", "marketing_1")
    op = run(app, state, "marketing_1")
    other = app.items("s", "marketing_1")[1]
    for ref, procedure, version in [
        (other["ref"], "RETRY_JOB", state["version"]),
        (state["ref"], "RESYNC_RECORD", state["version"]),
        (state["ref"], "RETRY_JOB", "other"),
    ]:
        with pytest.raises(SimError, match="KEY_CONFLICT"):
            app.act("s", "marketing_1", ref, procedure, op["key"], version)
    assert app.items("s", "marketing_1")[1] == other
    assert rows(app, "SELECT count(*) FROM operations") == [(1,)]


def test_delayed_file_requires_fresh_read(app):
    now = [500.]
    app = Simulator(app.path, clock=lambda: now[0], export_delay=6)
    state = first(app, "A05", "sales_1")
    op = run(app, state, "sales_1")
    check = app.verify("s", "sales_1", op["key"])
    assert not check["ok"] and not check["terminal"] and check["functional_check"] == "PENDING"
    with pytest.raises(SimError, match="NOT_READY"):
        app.output("s", "sales_1", state["ref"])
    now[0] += 10
    assert app.verify("s", "sales_1", op["key"])["ok"]


@pytest.mark.parametrize("change", [
    "UPDATE job_runs SET dependency_ok=0",
    "UPDATE job_runs SET retry_safe=0",
    "UPDATE job_runs SET error='PERMANENT'",
    "INSERT INTO exports VALUES('s','exp-2081',1,'Minggu ini','partial',0)",
])
def test_retry_rechecks_live_conditions(app, change):
    state = first(app, "A01", "marketing_1")
    update(app, change)
    with pytest.raises(SimError, match="UNSAFE_RETRY"):
        run(app, state, "marketing_1")
    assert rows(app, "SELECT count(*) FROM job_runs") == [(1,)]


@pytest.mark.parametrize("change,code", [
    ("UPDATE source_records SET version=version+1", "VERSION_CONFLICT"),
    ("UPDATE replicas SET version=version+1", "VERSION_CONFLICT"),
    ("UPDATE replicas SET local_edits=1", "UNSAFE_RESYNC"),
    ("UPDATE replicas SET busy=1", "UNSAFE_RESYNC"),
    ("UPDATE source_records SET field='payment'", "UNSAFE_RESYNC"),
])
def test_replica_rechecks_both_versions_and_scope(app, change, code):
    state = first(app, "W01", "operations_1")
    update(app, change)
    with pytest.raises(SimError, match=code):
        run(app, state, "operations_1")
    assert rows(app, "SELECT value FROM replicas") == [(state["replica_value"],)]
    assert not rows(app, "SELECT * FROM operations")


def test_transaction_rolls_back_if_action_receipt_cannot_be_recorded(app):
    state = first(app, "A01", "marketing_1")
    update(app, """CREATE TRIGGER refuse_receipt BEFORE INSERT ON operations
                   BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        run(app, state, "marketing_1")
    assert app.inspect("s", "marketing_1", state["ref"]) == state
    assert not rows(app, "SELECT * FROM exports")
    assert not rows(app, "SELECT * FROM operations")


def test_reset_is_scoped_and_atomic(app):
    state = first(app, "A01", "marketing_1")
    run(app, state, "marketing_1")
    other = first(app, "B01", "operations_1", space="other")
    with pytest.raises(ValueError):
        app.seed("s", "missing", reset=True)
    assert app.items("s", "marketing_1")[0]["downloadable"]
    app.seed("s", "D03", reset=True)
    assert not app.items("s", "marketing_1")
    assert not rows(app, "SELECT * FROM operations")
    assert not rows(app, "SELECT * FROM exports")
    assert app.inspect("other", "operations_1", other["ref"]) == other
    assert rows(app, "PRAGMA foreign_key_check") == []


def test_repeated_demo_opens_preserve_the_real_shared_file_and_other_pages(app):
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(app.seed, ["s"] * 4))
    initial = app.items("s", "marketing_1")
    assert [item["status"] for item in initial] == ["FAILED", "READY", "RUNNING"]
    assert app.items("s", "marketing_2") == initial
    ready_file = app.output("s", "marketing_1", initial[1]["ref"])
    for actor in ("customer_1", "customer_2", "operations_1", "operations_2", "sales_1", "hr_1", "finance_1"):
        assert app.items("s", actor)
        with pytest.raises(SimError, match="SCOPE_DENIED"):
            app.output("s", actor, initial[1]["ref"])
    run(app, app.inspect("s", "marketing_1", initial[0]["ref"]), "marketing_1")
    app.seed("s")
    assert app.items("s", "marketing_2")[0]["downloadable"]
    assert app.items("s", "marketing_1")[1:] == initial[1:]
    assert app.output("s", "marketing_2", initial[1]["ref"]) == ready_file


@pytest.mark.parametrize("change", [
    "UPDATE exports SET period='other'",
    "UPDATE exports SET body=replace(body,'Minggu ini','Minggu lalu')",
    "UPDATE exports SET body=replace(body,'exp-2081','exp-2082')",
    "UPDATE exports SET body=replace(body,'1280','1281')",
    "UPDATE exports SET body='malformed'",
    "UPDATE exports SET body=''",
    "DELETE FROM exports",
])
def test_verifier_reads_actual_contents_on_every_check(app, change):
    state = first(app, "A01", "marketing_1")
    op = run(app, state, "marketing_1")
    assert app.verify("s", "marketing_1", op["key"])["ok"]
    update(app, change)
    check = app.verify("s", "marketing_1", op["key"])
    assert not check["ok"] and not check["data_ok"] and check["functional_check"] == "FAIL"
    assert not app.items("s", "marketing_1")[0]["downloadable"]
    with pytest.raises(SimError, match="NOT_READY"):
        app.output("s", "marketing_1", state["ref"])


def test_matching_display_is_insufficient_if_either_stored_version_changed(app):
    state = first(app, "W01", "operations_1")
    op = run(app, state, "operations_1")
    update(app, "UPDATE source_records SET version=version+1")
    update(app, "UPDATE replicas SET version=version+1")
    check = app.verify("s", "operations_1", op["key"])
    assert check["functional_check"] == "PASS" and not check["data_ok"]
    assert not check["ok"] and check["reason"] == "DATA_MISMATCH"


def test_matching_data_and_display_still_require_operation_success(app):
    state = first(app, "W01", "operations_1")
    op = run(app, state, "operations_1")
    update(app, "UPDATE operations SET status='UNKNOWN'")
    check = app.verify("s", "operations_1", op["key"])
    assert check["functional_check"] == "PASS" and check["data_ok"]
    assert not check["ok"] and check["reason"] == "OPERATION_UNCONFIRMED"


def test_leave_confirmation_is_derived_from_a_stored_request_and_cannot_resubmit(app):
    state = first(app, "W10", "hr_1")
    assert state["signal"] == "CODE_DEFECT" and state["submission_count"] == 1
    assert state["reproduction"] and state["release"] and state["site"] == "people"
    with pytest.raises(SimError, match="WRITE_DENIED"):
        app.act("s", "hr_1", state["ref"], "SUBMIT_LEAVE", "duplicate", state["version"])
    assert app.inspect("s", "hr_1", state["ref"])["submission_count"] == 1
    update(app, "DELETE FROM leave_requests")
    missing = app.inspect("s", "hr_1", state["ref"])
    assert missing["signal"] == "CONFLICT" and missing["submission_count"] == 0
    assert "tersimpan sekali" not in missing["observation"]
