import hashlib
import logging
import sqlite3
import threading

from simulator import SimError

from .gateway import ModelError
from .policy import PROFILES, diagnose, needs_context, resolve_item
from .store import Conflict, iso

log = logging.getLogger("tara.worker")

UPDATES = {
    "SCOPE_DENIED": "Tara belum bisa memeriksa halaman itu. Tim IT akan membantu.",
    "UNKNOWN_SITE": "Situs itu belum terhubung ke Tara. Laporanmu sudah masuk ke tim IT.",
    "VERSION_CONFLICT": "Data berubah selama pemeriksaan. Tim IT akan memeriksa ulang.",
    "WRITE_DENIED": "Tara tidak punya izin untuk mengubah data ini. Tim IT akan menindaklanjuti.",
    "WRITE_DISABLED": "Tara hanya bisa memeriksa saat ini. Tim IT akan membantu.",
    "ACTIVE_JOB": "Laporan masih diproses. Tim IT akan memeriksa perkembangannya.",
    "OUTAGE": "Layanan masuk sedang bermasalah. Tim IT sudah menerima laporanmu.",
    "SLOW": "Halaman memang lambat dimuat. Tim IT akan mencari penyebabnya.",
    "VERIFICATION_FAILED": "Hasilnya belum sesuai. Tim IT akan memeriksa lebih lanjut.",
    "AMBIGUOUS_TARGET": "Bagian yang bermasalah masih belum jelas. Tim IT akan membantu.",
    "CLARIFICATION_TIMEOUT": "Belum ada jawaban tambahan. Tim IT akan melanjutkan pemeriksaan.",
    "OPERATION_UNKNOWN": "Hasilnya belum bisa dipastikan. Tim IT akan memeriksanya.",
    "INSUFFICIENT_EVIDENCE": "Tara belum bisa memastikan penyebabnya. Tim IT akan memeriksa laporanmu.",
    "UNSUPPORTED_ACTION": "Tara tidak mengubah data. Tim IT akan memeriksa permintaanmu.",
    "RELATED_REPORT": "Masalah yang muncul kembali sudah diteruskan ke tim IT.",
}


def escalate(t, now, code, team="it"):
    t.reason, t.team, t.question = code, team, None
    text = UPDATES.get(code, "Laporanmu sudah diteruskan ke tim IT untuk diperiksa.")
    if team != "it":
        text = "Tim pengembang sudah menerima laporanmu. Masalahnya masih terbuka."
        if t.before.get("component") == "leave-confirm":
            text = "Pengajuan cuti sudah diterima. Tidak perlu mengirim ulang. Tim pengembang akan memeriksa tampilannya."
    t.event(now, "ESCALATED", text, code=code)


def operation_key(t):
    parts = [t.space, t.site, "simulation", t.before["service"], t.procedure, t.ref, str(t.before["version"])]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


class Worker:
    def __init__(self, settings, store, sim, intelligence):
        self.settings, self.store, self.sim = settings, store, sim
        self.intelligence = intelligence
        self.clock = store.clock
        self.stop = threading.Event()

    def run(self):
        while not self.stop.is_set():
            try:
                if not self.tick():
                    self.stop.wait(0.25)
            except sqlite3.Error:
                log.error("Ticket store unavailable")
                self.stop.wait(2)

    def tick(self):
        job = self.store.lease()
        if not job:
            return False
        t, lease = job
        try:
            self.advance(t, lease)
        except Conflict:
            pass
        except (SimError, ModelError) as error:
            self.fail(t, lease, error.code)
        except sqlite3.Error:
            self.fail(t, lease, "AUDIT_UNAVAILABLE")
        except Exception as error:
            log.error("Worker step failed (%s)", type(error).__name__)
            self.fail(t, lease, "SERVICE_UNAVAILABLE")
        return True

    def fail(self, original, lease, code):
        t = self.store.get(original.space, original.id)
        if not t or t.status == "CLOSED":
            return
        if original.after and original.operation_key == t.operation_key:
            t.after = original.after
            t.functional_check = original.functional_check
            t.operation_id = original.operation_id
        if t.owner:
            t.reconciling = False
            t.reason = code
            t.note(self.clock(), "Tara", "Pemeriksaan berhenti. Periksa bukti sebelum melanjutkan.")
            t.event(self.clock(), "ESCALATED", "Tim yang menangani laporan sedang memeriksanya.", code=code)
        else:
            escalate(t, self.clock(), code)
        try:
            self.store.save(t, lease)
        except Conflict:
            pass

    def schedule(self, t, lease):
        self.store.save(t, lease, due=self.clock() + self.settings.step_delay)

    def advance(self, t, lease):
        now = self.clock()
        if t.status == "RECEIVED":
            if t.related_id:
                escalate(t, now, "RELATED_REPORT")
                return self.store.save(t, lease)
            t.event(now, "DIAGNOSING", "Tara sedang memeriksa laporanmu.")
            return self.schedule(t, lease)
        if t.status == "NEEDS_INFO":
            escalate(t, now, "CLARIFICATION_TIMEOUT")
            return self.store.save(t, lease)
        if t.status == "DIAGNOSING":
            return self.investigate(t, lease)
        if t.status == "EXECUTING":
            return self.execute(t, lease)
        if t.status == "VERIFYING" or t.reconciling:
            return self.verify(t, lease)
        self.store.save(t, lease)

    def start_call(self, t, lease, number):
        # A crash after a sent request must not reset the two-call allowance.
        if t.llm_calls != number - 1 or number > 2:
            raise ModelError("MODEL_UNAVAILABLE")
        t.llm_calls += 1
        self.store.save(t, lease, keep=True)

    def investigate(self, t, lease):
        items = self.sim.items(t.space, t.actor)
        item, question = resolve_item(items, t)
        sites = {i["site"] for i in items}
        if not t.site and len(sites) == 1:
            t.site = sites.pop()
        if item:
            t.site, t.ref, t.title = item["site"], item["ref"], item["title"]
        if t.site and t.site not in PROFILES:
            escalate(t, self.clock(), "UNKNOWN_SITE")
            return self.store.save(t, lease)
        if not item and not question:
            raise SimError("SCOPE_DENIED")
        if item:
            profile = PROFILES[t.site]
            t.profile_revision = profile["revision"]
            t.before = self.sim.inspect(t.space, t.actor, t.ref)
            question = needs_context(t)
        if not t.plan:
            self.start_call(t, lease, 1)
            t.plan = self.intelligence.plan(t, items)
        if question:
            if t.clarification_count:
                escalate(t, self.clock(), "AMBIGUOUS_TARGET")
                return self.store.save(t, lease)
            t.clarification_count, t.question = 1, question
            t.event(self.clock(), "NEEDS_INFO", question)
            return self.store.save(t, lease, due=self.clock()+86400)
        if t.before["signal"] in {"COMPLETE", "IN_SYNC"} and self.shared(t):
            t.event(self.clock(), "EXECUTING", "Ada proses untuk laporan yang sama. Tara akan memeriksa hasilnya.")
            return self.schedule(t, lease)
        self.start_call(t, lease, 2)
        t.proposal = self.intelligence.assess(t)
        proc, reason, team = diagnose(t, t.before)
        if not proc:
            escalate(t, self.clock(), reason, team)
        elif t.proposal["decision"] == "ESCALATE":
            escalate(t, self.clock(), "INSUFFICIENT_EVIDENCE")
        elif (t.proposal["decision"], t.proposal["reason_code"]) != (proc, reason):
            escalate(t, self.clock(), "INVALID_PROPOSAL")
        elif not self.settings.write_enabled:
            escalate(t, self.clock(), "WRITE_DISABLED")
        else:
            t.procedure = proc
            t.event(self.clock(), "EXECUTING", "Tara sedang menyiapkan ulang laporan." if proc == "RETRY_JOB"
                    else "Tara sedang memperbarui tampilan pesanan.")
            return self.schedule(t, lease)
        self.store.save(t, lease)

    def shared(self, t):
        recent = self.sim.recent(t.space, t.actor, t.ref)
        if not recent:
            return False
        started = self.store.reserved_at(recent["key"])
        if started is None or t.created > started:
            return False
        proof = self.sim.verify(t.space, t.actor, recent["key"])
        if not diagnose(t, proof["before"])[0]:
            return False
        t.before = proof["before"]
        t.procedure, t.operation_id = recent["procedure"], recent["operation_id"]
        t.operation_key, t.started = recent["key"], started
        t.note(self.clock(), "Tara", "Satu proses dipakai bersama. Tidak ada permintaan kedua.")
        return True

    def execute(self, t, lease):
        with self.store.actions:
            if not t.operation_key:
                current = self.sim.inspect(t.space, t.actor, t.ref)
                if current["version"] != t.before["version"]:
                    if not self.shared(t):
                        raise SimError("VERSION_CONFLICT")
                else:
                    proc, reason, _ = diagnose(t, current)
                    if proc != t.procedure or not proc:
                        raise SimError(reason)
                    if not self.settings.write_enabled:
                        raise SimError("WRITE_DISABLED")
                    t.operation_key, t.started = operation_key(t), self.clock()
                    self.store.save(t, lease, keep=True, reserve=True)
                    if t.write_attempts == 1:
                        try:
                            op = self.sim.act(t.space, t.actor, t.ref, t.procedure, t.operation_key,
                                              t.before["version"])
                            t.operation_id = op["operation_id"]
                        except TimeoutError:
                            t.note(self.clock(), "Tara", "Respons terputus. Periksa ID operasi tanpa mengulang tindakan.")
            t.event(self.clock(), "VERIFYING", "Tara sedang memeriksa apakah hasilnya sudah bisa digunakan.")
            self.schedule(t, lease)

    def verify(self, t, lease):
        if t.verify_attempts >= len(self.settings.verify_at):
            raise SimError("VERIFICATION_FAILED")
        t.verify_attempts += 1
        self.store.save(t, lease, keep=True)
        op = self.sim.lookup(t.space, t.actor, t.operation_key)
        proof = None
        if op:
            t.operation_id = op["operation_id"]
            proof = self.sim.verify(t.space, t.actor, t.operation_key)
            if (proof["operation_id"] != t.operation_id or proof["ref"] != t.ref
                    or proof["version"] != t.before["version"] or proof["procedure"] != t.procedure):
                raise SimError("OPERATION_UNKNOWN")
            t.after, t.functional_check = proof["after"], proof["functional_check"]
        verified = (proof and proof["ok"] and proof["data_ok"] and t.functional_check == "PASS"
                    and op["status"] == "SUCCEEDED")
        if not verified and not (proof and proof["terminal"]) and t.verify_attempts < len(self.settings.verify_at):
            due = max(self.clock(), t.started + self.settings.verify_at[t.verify_attempts])
            t.note(self.clock(), "Tara", f"Hasil pemeriksaan ke-{t.verify_attempts} belum dapat dikonfirmasi.")
            return self.store.save(t, lease, due=due)
        if t.reconciling:
            t.reconciling = False
            t.note(self.clock(), "Tara", "Pemeriksaan berhasil. Menunggu keputusan petugas." if verified
                   else "Hasil belum terverifikasi. Periksa proses sebelum tindakan lanjutan.")
            return self.store.save(t, lease)
        if not verified:
            raise SimError("VERIFICATION_FAILED" if op else "OPERATION_UNKNOWN")
        t.resolution_mode = "MANUAL" if t.manual else "AUTONOMOUS"
        summary = ("Laporan sudah bisa diunduh. Silakan buka kembali halaman laporan." if t.procedure == "RETRY_JOB"
                   else "Data pesanan sudah diperbarui. Silakan periksa kembali pesanannya.")
        t.event(self.clock(), "CLOSED", summary, by=t.owner or "Tara", code="VERIFIED")
        self.store.save(t, lease, evidence={
            "ticket_id": t.id, "operation_id": t.operation_id, "procedure": t.procedure, "target_ref": t.ref,
            "before": t.before, "after": t.after, "functional_check": t.functional_check,
            "verified_at": iso(self.clock()), "verified_by": "outcome_verifier",
            "resolution_mode": t.resolution_mode, "actor": t.owner or "Tara",
        })
