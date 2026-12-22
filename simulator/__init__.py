"""Niaga and Ruang Kerja use a separate application database and scoped reporter identities."""

import json
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from .fixtures import PURCHASES, pages
from .state import ORDER_FIELDS, PUBLIC, days, insert_page, snapshot, store_file


class SimError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _page(db, space, actor, ref):
    row = db.execute(
        """SELECT p.* FROM pages p JOIN readers r USING(space,ref)
           WHERE p.space=? AND r.actor=? AND p.ref=?""",
        (space, actor, ref),
    ).fetchone()
    if not row or row["fault"] == "denied" or row["site"] not in ("niaga", "people"):
        raise SimError("SCOPE_DENIED")
    return row


def _operation(row):
    if row is None:
        return None
    return {name: row[name] for name in ("key", "operation_id", "ref", "procedure", "version", "status")}


def _lookup(db, space, actor, key):
    return db.execute(
        """SELECT o.* FROM operations o JOIN readers r USING(space,ref)
           WHERE o.space=? AND r.actor=? AND o.key=?""",
        (space, actor, key),
    ).fetchone()


def _validate(state, procedure, expected_version):
    if not state["writable"] or state["site"] != "niaga":
        raise SimError("WRITE_DENIED")
    if state["version"] != expected_version:
        raise SimError("VERSION_CONFLICT")
    if procedure == "RETRY_JOB" and state["kind"] == "export":
        if (state["job_status"] != "FAILED" or not state["transient"] or state["running"]
                or not state["retry_safe"] or not state["dependency_ok"] or state["output_count"]):
            raise SimError("UNSAFE_RETRY")
    elif procedure == "RESYNC_RECORD" and state["kind"] == "order":
        if (state["field"] not in ORDER_FIELDS or state["source_version"] <= state["replica_version"]
                or state["conflict"] or state["running"]):
            raise SimError("UNSAFE_RESYNC")
    else:
        raise SimError("UNSUPPORTED_OPERATION")


def _download(db, page, now):
    if not snapshot(db, page, now)["downloadable"]:
        raise SimError("NOT_READY")
    return db.execute("SELECT body FROM exports WHERE space=? AND ref=?",
                      (page["space"], page["ref"])).fetchone()["body"]


class Simulator:
    def __init__(self, path: str, *, clock=time.time, export_delay=0.0):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.export_delay = export_delay
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @contextmanager
    def _db(self, *, write=False):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            if not write:
                db.execute("PRAGMA query_only = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def seed(self, space: str, case: str = "demo", *, reset=False):
        """Only the test harness can replace a workspace. Reopening a demo preserves its repairs."""
        if not isinstance(space, str) or not space.strip():
            raise SimError("SCOPE_DENIED")
        with self._db(write=True) as db:
            if reset:
                db.execute("DELETE FROM spaces WHERE space=?", (space,))
            if db.execute("INSERT OR IGNORE INTO spaces VALUES(?)", (space,)).rowcount == 0:
                return
            now = self.clock()
            for position, page in enumerate(pages(case)):
                insert_page(db, space, position, page, now)

    def items(self, space, actor) -> list[dict]:
        with self._db() as db:
            rows = db.execute(
                """SELECT p.* FROM pages p JOIN readers r USING(space,ref)
                   WHERE p.space=? AND r.actor=? ORDER BY p.position""",
                (space, actor),
            )
            result = []
            now = self.clock()
            for page in rows:
                state = snapshot(db, page, now)
                item = {key: state[key] for key in PUBLIC}
                if page["kind"] == "export":
                    item["performance"] = days(db, space, page["ref"])
                if page["ref"] in PURCHASES and page["fault"] != "denied":
                    item["purchase"] = dict(zip(("product", "quantity", "price", "shipping", "date"),
                                                PURCHASES[page["ref"]], strict=True))
                if page["ref"] == "leave-confirm":
                    item["leave"] = {"type": "Cuti tahunan", "period": "28 sampai 29 Des 2026", "duration": "2 hari"}
                result.append(item)
            return result

    def inspect(self, space, actor, ref) -> dict:
        with self._db() as db:
            return snapshot(db, _page(db, space, actor, ref), self.clock())

    def output(self, space, actor, ref) -> str:
        with self._db() as db:
            return _download(db, _page(db, space, actor, ref), self.clock())

    def revoke(self, space, ref):
        with self._db(write=True) as db:
            if not db.execute("UPDATE pages SET writable=0 WHERE space=? AND ref=?", (space, ref)).rowcount:
                raise SimError("SCOPE_DENIED")

    def lookup(self, space, actor, key) -> dict | None:
        with self._db() as db:
            return _operation(_lookup(db, space, actor, key))

    def recent(self, space, actor, ref) -> dict | None:
        with self._db() as db:
            row = db.execute(
                """SELECT o.* FROM operations o JOIN readers r USING(space,ref)
                   WHERE o.space=? AND r.actor=? AND o.ref=? ORDER BY o.completed_at DESC, o.rowid DESC LIMIT 1""",
                (space, actor, ref),
            ).fetchone()
            return _operation(row)

    def act(self, space, actor, ref, procedure, key, expected_version) -> dict:
        if not isinstance(key, str) or not key.strip() or len(key) > 256:
            raise SimError("INVALID_KEY")
        with self._db(write=True) as db:
            page = _page(db, space, actor, ref)
            old = db.execute("SELECT * FROM operations WHERE space=? AND key=?", (space, key)).fetchone()
            if old is not None:
                if (old["ref"], old["procedure"], old["version"]) != (ref, procedure, expected_version):
                    raise SimError("KEY_CONFLICT")
                return _operation(old)
            now = self.clock()
            state = snapshot(db, page, now)
            _validate(state, procedure, expected_version)
            fault = page["fault"]
            if fault == "race":
                # An independent edit wins after the read. Keep it when rejecting the stale request.
                db.execute("UPDATE source_records SET version=version+1 WHERE space=? AND ref=?", (space, ref))
                db.execute("UPDATE replicas SET busy=1 WHERE space=? AND ref=?", (space, ref))
            else:
                if procedure == "RETRY_JOB":
                    attempt = int(expected_version) + 1
                    db.execute(
                        "INSERT INTO job_runs VALUES(?,?,?,?,?,?,?,?)",
                        (space, ref, attempt, "SUCCEEDED", "", True, True, now),
                    )
                    available_at = now + self.export_delay if fault == "delay" else now
                    store_file(db, space, ref, attempt, available_at)
                else:
                    updated = db.execute(
                        """UPDATE replicas SET value=?, version=?
                           WHERE space=? AND ref=? AND version=? AND busy=0 AND local_edits=0""",
                        (state["source_value"], state["source_version"], space, ref, state["replica_version"]),
                    )
                    if updated.rowcount != 1:
                        raise SimError("VERSION_CONFLICT")
                db.execute(
                    "INSERT INTO operations VALUES(?,?,?,?,?,?,?,?,?)",
                    (space, key, "op_" + uuid4().hex, ref, procedure, expected_version,
                     "SUCCEEDED", json.dumps(state), now),
                )
                operation = _operation(_lookup(db, space, actor, key))
        if fault == "race":
            raise SimError("VERSION_CONFLICT")
        if fault == "lost_response":
            raise TimeoutError("Application response lost")
        return operation

    def verify(self, space, actor, key) -> dict:
        with self._db() as db:
            op = _lookup(db, space, actor, key)
            if op is None:
                raise SimError("SCOPE_DENIED")
            page = _page(db, space, actor, op["ref"])
            now = self.clock()
            after = snapshot(db, page, now)
            before = json.loads(op["before_state"])
            if op["procedure"] == "RETRY_JOB":
                data_ok = (
                    after["attempts"] == before["attempts"] + 1
                    and after["period"] == before["period"] and after["output_count"] == 1
                    and after["job_status"] == "SUCCEEDED" and after["signal"] in ("COMPLETE", "PENDING")
                )
                try:
                    function_ok = bool(_download(db, page, now))
                except SimError:
                    function_ok = False
            else:
                data_ok = (
                    after["replica_version"] == after["source_version"] == before["source_version"]
                    and after["replica_value"] == after["source_value"] == before["source_value"]
                    and after["field"] == before["field"] and not after["conflict"]
                )
                function_ok = after["value"] == before["source_value"]
            ok = op["status"] == "SUCCEEDED" and data_ok and function_ok
            pending = after["signal"] == "PENDING"
            reason = after["signal"]
            if op["status"] != "SUCCEEDED":
                reason = "OPERATION_UNCONFIRMED"
            elif not data_ok and reason in ("IN_SYNC", "COMPLETE"):
                reason = "DATA_MISMATCH"
            return {
                **_operation(op), "ok": ok, "terminal": ok or after["signal"] not in ("VIEW_LAG", "PENDING"),
                "before": before, "after": after, "data_ok": data_ok,
                "functional_check": "PASS" if function_ok else "PENDING" if pending else "FAIL",
                "reason": "VERIFIED" if ok else reason, "verified_at": now,
            }
