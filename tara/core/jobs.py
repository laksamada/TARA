"""A small durable queue. Triage and analysis use separate workers so one cannot block the other."""
import logging
import threading

from . import flow

LOG = logging.getLogger("tara")
LEASE = {"triage": 90, "analysis": 180}
ATTEMPTS = 2


class Cancelled(Exception):
    pass


class Job:
    """A claimed row. stage() renews the lease and notices cancellation."""
    def __init__(self, database, row, clock):
        self.database, self.row, self.clock = database, dict(row), clock

    def __getitem__(self, key):
        return self.row[key]

    def owns(self, db):
        return db.execute("SELECT 1 FROM jobs WHERE id=? AND state='running' AND attempt=? AND lease>?",
                          (self["id"], self["attempt"], self.clock())).fetchone() is not None

    def stage(self, text=None):
        now = self.clock()
        with self.database.write() as db:
            if not self.owns(db):
                raise Cancelled()
            db.execute("UPDATE jobs SET lease=?,stage=coalesce(?,stage) WHERE id=?",
                       (now + LEASE[self["kind"]], text, self["id"]))

    def finish(self, db, state="done", error=None):
        """Call inside the same transaction that stores the result."""
        if not self.owns(db):
            raise Cancelled()
        db.execute("UPDATE jobs SET state=?,error=?,finished=?,lease=0 WHERE id=?",
                   (state, error, self.clock(), self["id"]))


def claim(database, kind, clock):
    now = clock()
    where = "kind=? AND (state='queued' OR state='running' AND lease<=?)"
    with database.read() as db:
        if not db.execute(f"SELECT 1 FROM jobs WHERE {where} LIMIT 1", (kind, now)).fetchone():
            return None
    with database.write() as db:
        row = db.execute(f"""UPDATE jobs SET state='running',attempt=attempt+1,lease=?,started=coalesce(started,?)
            WHERE id=(SELECT id FROM jobs WHERE {where} ORDER BY created,rowid LIMIT 1) RETURNING *""",
                         (now + LEASE[kind], now, kind, now)).fetchone()
    return Job(database, row, clock) if row else None


def work(database, kind, clock, handler, failed):
    """Run one job. `failed(db, job, message)` moves the record somewhere a person will see it."""
    job = claim(database, kind, clock)
    if job is None:
        return False
    try:
        if job["attempt"] > ATTEMPTS:
            raise TimeoutError()
        handler(job)
    except Cancelled:
        pass
    except Exception as exc:
        LOG.warning("%s job stopped (%s)", kind, type(exc).__name__)
        message = "Pemeriksaan terhenti sebelum selesai."
        with database.write() as db:
            if job.owns(db):
                failed(db, job, message)
                job.finish(db, "failed", message)
    return True


def cancel(db, now, job_id, actor):
    row = db.execute("""UPDATE jobs SET state='cancelled',finished=?,lease=0,error='Dibatalkan'
                        WHERE id=? AND state IN ('queued','running') RETURNING *""", (now, job_id)).fetchone()
    if row and row["kind"] == "analysis":
        db.execute("UPDATE problems SET status='open',updated=? WHERE id=? AND status='analysing'", (now, row["ref"]))
        flow.event(db, now, row["org_id"], "cancelled", "Pencarian penyebab dibatalkan.", problem=row["ref"], actor=actor)
    return row


class Workers:
    """Background threads for a single server process."""
    def __init__(self, tasks):
        self.stop, self.threads = threading.Event(), []
        self.tasks = tasks

    def _loop(self, task, pause):
        while not self.stop.is_set():
            try:
                if task():
                    continue
            except Exception as exc:
                LOG.warning("Worker paused (%s)", type(exc).__name__)
            self.stop.wait(pause)

    def start(self):
        for task, pause in self.tasks:
            thread = threading.Thread(target=self._loop, args=(task, pause), daemon=True)
            thread.start()
            self.threads.append(thread)

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(5)
