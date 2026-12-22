"""Durable tickets, scoped investigations and verified changes shared across reports."""
import hashlib
import json
import logging
import re
import secrets
import threading
import time
from dataclasses import replace
from datetime import datetime, timezone

from backend.gateway import ModelError
from shop.triage import scrub
from workapps.storage import connect
from . import scope
from .contracts import Denied, Profile, Target
from .policy import NO_ACTION, inspect_allowed, recommend

LOG = logging.getLogger("tara")
OTHER = Profile("other", "Aplikasi lain", "IT Support", "", "", frozenset())
UNKNOWN = "Belum ada pemeriksaan yang cocok. Tim IT perlu menelusuri laporanmu."
ACTIVE = "status IN ('queued','investigating','verifying')"


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="milliseconds")


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def public(row):
    return {**{k: row[k] for k in ("id", "project", "message", "status", "answer", "team",
                                   "problem_id", "outcome", "jira_key")},
            "steps": json.loads(row["steps"]), "handoff": json.loads(row["handoff"]),
            "verified": bool(row["verified"]), "created_at": iso(row["created"]), "updated_at": iso(row["updated"])}


class Engine:
    def __init__(self, path, projects, settings, *, gateway=None, clock=time.time):
        self.path, self.projects, self.settings = path, projects, settings
        self.jira = None
        self._change_lock = threading.Lock()
        self.gateway, self.clock = gateway, clock
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with connect(path, write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS spaces(
               id TEXT PRIMARY KEY, org TEXT NOT NULL, session TEXT UNIQUE, csrf TEXT, created REAL,
               window REAL DEFAULT 0, hits INTEGER DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS invites(
                digest TEXT PRIMARY KEY, issuer TEXT REFERENCES spaces(id), org TEXT, expires REAL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS tickets(
               id TEXT PRIMARY KEY, space TEXT REFERENCES spaces(id), org TEXT NOT NULL, nonce TEXT,
               project TEXT, release TEXT, reference TEXT, input_hash TEXT,
               message TEXT, status TEXT, created REAL, updated REAL, answer TEXT, team TEXT,
               steps TEXT DEFAULT '[]', handoff TEXT DEFAULT '[]', verified INTEGER DEFAULT 0,
               lease REAL DEFAULT 0, attempt INTEGER DEFAULT 0, operation TEXT, outcome TEXT,
               problem_id TEXT, jira_key TEXT, UNIQUE(space,nonce))""")
            db.execute("CREATE INDEX IF NOT EXISTS by_space ON tickets(space, created)")
            db.execute("CREATE INDEX IF NOT EXISTS by_status ON tickets(status, lease)")
            db.execute("CREATE INDEX IF NOT EXISTS recent_tickets ON tickets(created)")
            db.execute("CREATE INDEX IF NOT EXISTS recent_spaces ON spaces(created)")
            db.execute("CREATE INDEX IF NOT EXISTS by_problem ON tickets(org,problem_id)")
            db.execute("""CREATE TABLE IF NOT EXISTS problems(
               id TEXT PRIMARY KEY, org TEXT, project TEXT, release TEXT, fingerprint TEXT,
               opened REAL, fixed REAL, operation TEXT UNIQUE, UNIQUE(org,project,release,fingerprint))""")

    def projects_for(self):
        return [v.profile.public() for v in self.projects.values()] + [OTHER.public()]

    def provision(self, org=None):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        target = Target(org or secrets.token_hex(16), secrets.token_hex(16))
        now = self.clock()
        with connect(self.path, write=True) as db:
            if db.execute("SELECT count(*) FROM spaces WHERE created>?", (now-86400,)).fetchone()[0] >= 600:
                raise OverflowError()
            db.execute("INSERT INTO spaces(id,org,session,csrf,created) VALUES(?,?,?,?,?)",
                       (target.user, target.org, digest(token), csrf, now))
            for project in self.projects.values():
                project.provision(target, now)
        return token, csrf, target

    def invite(self, target):
        now, code = self.clock(), secrets.token_urlsafe(32)
        with connect(self.path, write=True) as db:
            db.execute("DELETE FROM invites WHERE expires<=?", (now,))
            count = db.execute("SELECT count(*) FROM invites WHERE org=?", (target.org,)).fetchone()[0]
            if count >= 10:
                raise OverflowError()
            db.execute("INSERT INTO invites VALUES(?,?,?,?)", (digest(code), target.user, target.org, now+900))
        return code

    def join(self, target, code):
        now = self.clock()
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with connect(self.path, write=True) as db:
            row = db.execute("SELECT * FROM invites WHERE digest=? AND expires>?", (digest(code), now)).fetchone()
            if not row or row["org"] == target.org:
                raise LookupError()
            if (db.execute("SELECT 1 FROM tickets WHERE space=?", (target.user,)).fetchone()
                    or db.execute("SELECT count(*) FROM spaces WHERE org=?", (target.org,)).fetchone()[0] > 1
                    or db.execute("SELECT 1 FROM invites WHERE issuer=?", (target.user,)).fetchone()):
                raise ValueError("Gunakan jendela privat agar pekerjaan di ruang semula tetap bisa diakses.")
            if db.execute("SELECT count(*) FROM spaces WHERE org=?", (row["org"],)).fetchone()[0] >= 12:
                raise OverflowError()
            for app in self.projects.values():
                if hasattr(app, "started") and app.started(target):
                    raise ValueError("Buka tautan di jendela privat untuk menjaga pekerjaan sebelumnya.")
            db.execute("DELETE FROM invites WHERE digest=?", (digest(code),))
            changed = db.execute("UPDATE spaces SET org=?,csrf=?,session=? WHERE id=? AND org=?",
                                 (row["org"], csrf, digest(token), target.user, target.org)).rowcount
            if not changed:
                raise LookupError()
        return token, csrf

    def present(self, row):
        value = public(row)
        if self.jira and self.jira.configured and row["problem_id"]:
            info = self.jira.status(digest("tara/" + row["problem_id"])[:32])
            value["jira_key"] = info["key"] if info["state"] == "sent" else None
        return value

    def ticket(self, target, key):
        with connect(self.path) as db:
            row = db.execute("SELECT * FROM tickets WHERE space=? AND org=? AND id=?",
                             (target.user, target.org, key)).fetchone()
            if not row:
                raise LookupError()
            return self.present(row)

    def list(self, target):
        with connect(self.path) as db:
            return [self.present(r) for r in db.execute("""SELECT * FROM tickets WHERE space=? AND org=?
                ORDER BY created DESC,rowid DESC LIMIT 100""", (target.user, target.org))]

    def submit(self, target, nonce, project, text, reference=None):
        if len(text) > 800 or re.search(r"[\x00-\x08\x0e-\x1f\x7f\ud800-\udfff]", text):
            raise ValueError("Cek lagi isi laporan.")
        message = scrub(text)
        if len(message) < 3:
            raise ValueError("Ceritakan apa yang terjadi.")
        if project not in self.projects and project != "other":
            raise LookupError()
        adapter = self.projects.get(project)
        profile = adapter.profile if adapter else OTHER
        if "[disamarkan]" in message:
            raise ValueError("Hapus nomor pribadi, tautan atau informasi rahasia dari laporan.")
        scope.check(message, connected=bool(adapter))
        now = self.clock()
        fingerprint = digest(encode([message, project, reference]))
        with connect(self.path, write=True) as db:
            if not db.execute("SELECT 1 FROM spaces WHERE id=? AND org=?", (target.user, target.org)).fetchone():
                raise LookupError()
            prior = db.execute("SELECT * FROM tickets WHERE space=? AND nonce=?", (target.user, nonce)).fetchone()
            if prior:
                if prior["input_hash"] != fingerprint:
                    raise ValueError("Permintaan ini sudah dipakai untuk laporan berbeda.")
                return public(prior)
            total, personal = db.execute("SELECT count(*),coalesce(sum(space=?),0) FROM tickets WHERE created>?",
                                         (target.user, now-60)).fetchone()
            if total >= 65 or personal >= 10:
                raise OverflowError()
            if reference and project != "forms":
                raise ValueError("Referensi tidak cocok dengan aplikasi.")
            if hasattr(adapter, "context"):
                reference = adapter.context(replace(target, reference=reference))
            key = "TA-" + secrets.token_hex(5).upper()
            row = db.execute("""INSERT INTO tickets(id,space,org,nonce,project,release,reference,input_hash,
                                message,status,created,updated,answer,team)
                                VALUES (?,?,?,?,?,?,?,?,?,'queued',?,?,'Laporan diterima.','Tara') RETURNING *""",
                             (key, target.user, target.org, nonce, project, profile.release,
                              reference, fingerprint, message, now, now)).fetchone()
        return public(row)

    def claim(self):
        now = self.clock()
        where = ACTIVE + " AND lease<=?"
        with connect(self.path) as db:
            if not db.execute(f"SELECT 1 FROM tickets WHERE {where} LIMIT 1", (now,)).fetchone():
                return None
        with connect(self.path, write=True) as db:
            row = db.execute(f"""UPDATE tickets SET lease=?, attempt=attempt+1,
                status=CASE WHEN operation IS NULL THEN 'investigating' ELSE 'verifying' END,
                updated=?, answer='Tara sedang memeriksa laporan.'
                WHERE id=(SELECT id FROM tickets WHERE {where} ORDER BY created,rowid LIMIT 1)
                RETURNING *""", (now+65, now, now)).fetchone()
        return dict(row) if row else None

    def save(self, job):
        job["updated"] = self.clock()
        with connect(self.path, write=True) as db:
            changed = db.execute("""UPDATE tickets SET updated=:updated,answer=:answer,steps=:steps,
                status=:status,verified=:verified,team=:team,handoff=:handoff,operation=:operation,
                problem_id=:problem_id,outcome=:outcome
                WHERE id=:id AND space=:space AND org=:org AND attempt=:attempt AND lease>:updated
                AND status IN ('investigating','verifying')""", job).rowcount
            if changed != 1:
                raise Denied()
            if job["verified"]:
                linked = db.execute("""UPDATE problems SET fixed=coalesce(fixed,:updated)
                    WHERE id=:problem_id AND org=:org AND operation=:operation""", job).rowcount
                if linked != 1:
                    raise Denied()

    def link(self, job, finding, *, procedure=None):
        now = self.clock()
        if not finding.fingerprint or not finding.handoff:
            raise Denied()
        with connect(self.path, write=True) as db:
            lease = db.execute("SELECT 1 FROM tickets WHERE id=:id AND attempt=:attempt AND lease>:now "
                               "AND status='investigating'", {**job, "now": now}).fetchone()
            if not lease:
                raise Denied()
            index = (job["org"], job["project"], job["release"], finding.fingerprint)
            db.execute("""INSERT OR IGNORE INTO problems(id,org,project,release,fingerprint,opened)
                       VALUES(?,?,?,?,?,?)""", ("PB-"+secrets.token_hex(5).upper(), *index, now))
            row = db.execute("""SELECT id,operation,fixed FROM problems
                             WHERE org=? AND project=? AND release=? AND fingerprint=?""", index).fetchone()
            if procedure and not row["operation"]:
                target = Target(job["org"], job["space"], job["reference"])
                if procedure.context(target) != target.reference:
                    raise Denied()
            job["problem_id"] = row["id"]
            if procedure is None:
                return False
            if row["operation"]:
                job["operation"] = row["operation"]
                return False
            key = digest(encode([*index, job["id"]]))
            db.execute("UPDATE problems SET operation=? WHERE id=?", (key, row["id"]))
            job["operation"] = key
            db.execute("""UPDATE tickets SET problem_id=:problem_id,operation=:operation,
                       steps=:steps,status='verifying' WHERE id=:id""", job)
            return True

    def process_one(self):
        job = self.claim()
        if not job:
            return False
        steps = json.loads(job["steps"])

        def log(kind, title, detail, **extra):
            steps.append(dict(kind=kind, title=title, detail=detail, at=iso(self.clock()), **extra))
            job["steps"] = encode(steps)

        try:
            status, team, answer = self.investigate(job, log)
        except (Denied, ModelError) as exc:
            reason = ("Izin atau kondisi aplikasi berubah. Tim IT perlu melanjutkan pemeriksaan."
                      if isinstance(exc, Denied) else "Analisis model belum tersedia. Tim IT perlu memeriksa laporan.")
            status, team, answer = "it", "IT Support", reason
        except Exception as exc:
            LOG.warning("Investigation interrupted (%s)", type(exc).__name__)
            status, team, answer = "it", "IT Support", "Pemeriksaan belum tuntas. Tim IT perlu melanjutkan."
        if status == "it":
            log("handoff", "Masuk ke IT Support", answer)
        outcome = {"resolved": "code_fix", "explained": "expected"}.get(status, "escalated")
        job.update(status=status, team=team, answer=answer, verified=int(status == "resolved"), outcome=outcome)
        try:
            self.save(job)
        except Denied:
            pass  # Expired claims can only be finalized by the current worker.
        return True

    def current(self, job, project, cfg):
        if (cfg.release != job["release"] or cfg.key != job["project"] or project.profile != cfg
                or self.projects.get(cfg.key) is not project or job["lease"] <= self.clock()):
            raise Denied()

    def investigate(self, job, log):
        project = self.projects.get(job["project"])
        if not project:
            return "it", "IT Support", "Aplikasi ini belum terhubung. Tim IT perlu memeriksa laporanmu."
        cfg = project.profile
        target = Target(job["org"], job["space"], job["reference"])
        self.current(job, project, cfg)
        if job["operation"]:
            return self.verify(project, cfg, target, job, log)
        if job["attempt"] > 1:
            return "it", "IT Support", "Pemeriksaan terputus. Belum ada perubahan yang dapat dikonfirmasi."
        log("context", cfg.name, cfg.description or f"Rilis {cfg.release}.")
        text = scope.clean(job["message"])
        if NO_ACTION.search(text) or not project.relevant(text):
            return "it", "IT Support", UNKNOWN
        if not inspect_allowed(self.gateway, cfg, text):
            return "it", "IT Support", UNKNOWN
        self.current(job, project, cfg)
        finding = project.diagnose(target, log)
        self.current(job, project, cfg)
        if finding.signal == "PREVIOUS_FIX":
            with connect(self.path) as db:
                prior = db.execute("""SELECT id,operation FROM problems
                    WHERE org=? AND project=? AND release=? AND fingerprint=? AND operation IS NOT NULL""",
                    (target.org, cfg.key, cfg.release, finding.fingerprint)).fetchone()
            if not prior:
                raise Denied()
            job.update(operation=prior["operation"], problem_id=prior["id"])
            log("decision", "Perbaikan bersama", "Laporan ini terkait dengan bug yang sama. Tara memeriksa hasilnya.")
            return self.verify(project, cfg, target, job, log)
        if finding.signal == "UNCERTAIN":
            return "it", "IT Support", finding.summary + " Tim IT perlu menindaklanjuti."
        if finding.signal == "EXPECTED":
            log("decision", "Validasi berfungsi sesuai aturan", "Tidak ada kode atau data yang diubah.")
            return "explained", "Tara", finding.summary
        self.save(job)
        granted = bool(finding.signal == "PATCH_AVAILABLE" and cfg.operation and cfg.required
                       and cfg.required <= cfg.permissions and self.settings.write_enabled)
        plan = recommend(self.gateway, cfg, finding, text, granted)
        self.current(job, project, cfg)
        if plan.assessment == "CODE_DEFECT" and plan.action == "DEVELOPER" and cfg.team:
            self.link(job, finding)
            log("decision", "Perubahan perlu persetujuan", "Tara tidak memiliki izin untuk mengubah kode sumber.")
            job["handoff"] = encode(finding.handoff)
            log("handoff", cfg.team, "Bukti dan langkah untuk mengulangi masalah masuk ke antrean pengembang.")
            return "developer", cfg.team, finding.summary + " Perbaikan menunggu tim pengembang."
        if granted and plan.assessment == "REVIEWED_FIX" and plan.action == "APPLY_REVIEWED_FIX":
            # Readers may diagnose concurrently. Serialize only reservation and promotion, not model calls.
            with self._change_lock:
                self.current(job, project, cfg)
                if not self.settings.write_enabled:
                    raise Denied()
                log("decision", "Perbaikan sudah disetujui", cfg.action_label)
                first = self.link(job, finding, procedure=project)
                job.update(status="verifying", answer="Tara sedang menguji perbaikan.")
                self.save(job)
                if first:
                    self.current(job, project, cfg)
                    if not self.settings.write_enabled:
                        raise Denied()
                    project.apply(target, finding.fingerprint, job["operation"])
                    log("action", "Versi baru aktif", cfg.changed, snippet=cfg.operation)
                else:
                    log("decision", "Perbaikan bersama", "Periksa hasil perubahan yang sudah ada tanpa menjalankannya lagi.")
            return self.verify(project, cfg, target, job, log)
        return "it", "IT Support", "Bukti dan rekomendasi belum sejalan. Tim IT perlu memeriksa kembali."

    def verify(self, project, cfg, target, job, log):
        self.current(job, project, cfg)
        if not cfg.operation or not cfg.required or not cfg.required <= cfg.permissions:
            raise Denied()
        passed, detail = project.verify(target, job["operation"])
        self.current(job, project, cfg)
        log("verify", "Hasil dan uji regresi" if passed else "Perbaikan belum terverifikasi", detail)
        if passed:
            return "resolved", "Tara", cfg.success
        return "it", "IT Support", "Hasilnya belum terverifikasi. Tim IT perlu melanjutkan."
