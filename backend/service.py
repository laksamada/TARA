import hashlib
import time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from simulator import Simulator, SimError

from .config import TEAM_NAMES, USERS
from .gateway import Gateway
from .intelligence import Intelligence
from .policy import KNOWN_SITES, PROFILES, diagnose, visible
from .store import Conflict, Store, Ticket, iso
from .worker import Worker


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class SignIn(Input):
    actor: str = "marketing_1"


class Report(Input):
    message: str = Field(min_length=1, max_length=1000)
    ref: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9-]{1,60}$")
    site: str | None = Field(default=None, max_length=40)
    related_id: str | None = Field(default=None, pattern=r"^TR-\d{5}$")


class Change(Input):
    version: int = Field(ge=1)
    message: str | None = Field(default=None, min_length=1, max_length=1000)
    team: Literal["it", "dev_niaga", "dev_people"] | None = None
    summary: str | None = Field(default=None, min_length=1, max_length=500)
    evidence: str | None = Field(default=None, min_length=1, max_length=1000)


def require(condition, detail="Tindakan tidak diizinkan.", status=403):
    if not condition:
        raise HTTPException(status, detail)


class Service:
    def __init__(self, settings, *, clock=time.time, simulator=None, intelligence=None):
        self.settings, self.clock = settings, clock
        self.store = Store(settings.tickets, clock=clock)
        self.sim = simulator or Simulator(settings.application, clock=clock)
        if intelligence is None:
            gateway = Gateway(settings) if settings.provider == "openrouter" else None
            intelligence = Intelligence(gateway)
        self.worker = Worker(settings, self.store, self.sim, intelligence)

    def submit(self, space, actor, request, key):
        require(USERS[actor]["role"] in {"employee", "customer"})
        if request.site:
            require(request.site in KNOWN_SITES, "Pilih situs yang tersedia.", 422)
        site, title = request.site, "Laporan kendala"
        if request.ref:
            item = next((i for i in self.sim.items(space, actor) if i["ref"] == request.ref), None)
            require(item and (not site or item["site"] == site), "Halaman tidak tersedia.", 404)
            site, title = item["site"], item["title"]
        if request.related_id:
            previous = self.ticket(space, actor, request.related_id)
            require(previous.status == "CLOSED", "Tiket sebelumnya masih ditangani.", 409)
            title, site = previous.title, previous.site
            require(request.ref in {previous.ref, None})
        t = Ticket(id="", space=space, actor=actor, message=request.message,
                   ref=previous.ref if request.related_id else request.ref, site=site, title=title,
                   related_id=request.related_id, created=self.clock(),
                   model=self.settings.model if self.settings.provider == "openrouter" else "mock")
        fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        return self.store.create(t, key, fingerprint)

    def ticket(self, space, actor, tid):
        t = self.store.get(space, tid)
        require(t and visible(t, actor), "Tiket tidak ditemukan.", 404)
        return t

    def can_repair(self, t):
        return (t.status == "ESCALATED" and t.owner == "it_1" and t.team == "it" and not t.reconciling
                and not t.operation_key and not t.related_id and self.settings.write_enabled
                and bool(t.before) and bool(diagnose(t, t.before)[0]))

    def view(self, t, actor):
        staff = USERS[actor]["role"] in {"it", "developer"}
        result = {
            "id": t.id, "message": t.message, "ref": t.ref, "site": t.site, "title": t.title,
            "status": t.status, "summary": t.summary, "version": t.version, "question": t.question,
            "created_at": iso(t.created), "updated_at": iso(t.updated),
            "closed_at": iso(t.updated) if t.status == "CLOSED" else None,
            "team": t.team, "owner": USERS.get(t.owner) if staff else None,
            "resolution_mode": t.resolution_mode, "related_id": t.related_id,
            "events": [{k: e[k] for k in ("at", "status", "text")} for e in t.events],
        }
        if staff:
            result["staff"] = {
                "reporter": USERS[t.actor], "reason": t.reason, "before": t.before, "after": t.after,
                "service": t.before.get("service", t.site or "portal"), "operation_id": t.operation_id,
                "procedure": t.procedure, "functional_check": t.functional_check, "model": t.model,
                "write_attempts": t.write_attempts, "verify_attempts": t.verify_attempts,
                "llm_calls": t.llm_calls, "notes": t.notes, "can_repair": self.can_repair(t),
                "reconciling": t.reconciling, "plan": t.plan, "proposal": t.proposal,
                "profile_revision": t.profile_revision, "changes": t.events,
            }
        return result

    def change(self, space, actor, tid, action, change):
        with self.store.actions:
            t = self.ticket(space, actor, tid)
            if t.version != change.version or t.status == "CLOSED":
                raise Conflict
            now, u = self.clock(), USERS[actor]
            if action == "reply":
                require(actor == t.actor and t.status == "NEEDS_INFO" and change.message)
                if now >= t.updated+86400:
                    raise Conflict
                t.answer, t.question = change.message, None
                t.event(now, "DIAGNOSING", "Jawaban diterima. Tara melanjutkan pemeriksaan.", actor)
                t.note(now, u["name"], t.answer)
                self.store.save(t, due=now)
                return t
            require(u["role"] in {"it", "developer"})
            if action == "claim":
                require(not t.owner and (u["role"] == "it" or u["team"] == t.team))
                t.team, t.owner, t.question = u["team"], actor, None
                if not t.before and t.ref and t.site in PROFILES:
                    try:
                        t.before = self.sim.inspect(space, t.actor, t.ref)
                        t.profile_revision = PROFILES[t.site]["revision"]
                    except SimError:
                        t.reason = "SCOPE_DENIED"
                t.reconciling = bool(t.operation_key and t.status in {"EXECUTING", "VERIFYING"})
                if t.reconciling:
                    t.note(now, u["name"], "Proses sudah dikirim. Tunggu hasil pemeriksaan sebelum mengambil tindakan.")
                t.reason = t.reason or "MANUAL_TAKEOVER"
                t.event(now, "ESCALATED", f'{TEAM_NAMES[t.team]} sedang menangani laporanmu.', actor, "MANUAL_TAKEOVER")
                self.store.save(t, due=now if t.reconciling else None)
                return t
            require(t.status == "ESCALATED" and t.owner == actor)
            require(not t.reconciling, "Pemeriksaan proses masih berjalan.", 409)
            if action == "repair":
                require(self.can_repair(t))
                t.procedure = diagnose(t, t.before)[0]
                t.manual = True
                t.event(now, "EXECUTING", "Tim IT sedang menjalankan perbaikan.", actor, "MANUAL_REPAIR")
                self.store.save(t, due=now)
                return t
            if action == "resolve":
                require(change.summary and change.evidence, "Tulis hasil dan bukti pemeriksaan.", 422)
                t.resolution_mode = "MANUAL"
                t.note(now, u["name"], change.evidence)
                t.event(now, "CLOSED", change.summary, actor, "MANUAL_RESOLUTION")
                self.store.save(t, evidence={
                    "ticket_id": tid, "actor": actor, "verified_at": iso(now), "resolution_mode": "MANUAL",
                    "evidence": change.evidence, "summary": change.summary, "operation_id": t.operation_id,
                })
                return t
            require(action in {"note", "assign"} and change.message, "Tambahkan catatan.", 422)
            if action == "assign":
                require(change.team in {"it", {"niaga": "dev_niaga", "people": "dev_people"}.get(t.site)}
                        and change.team and change.team != t.team)
                t.team, t.owner = change.team, None
                t.event(now, "ESCALATED", f"Laporanmu diteruskan ke {TEAM_NAMES[t.team]}.", actor, "ASSIGNED")
            t.note(now, u["name"], change.message)
            self.store.save(t)
            return t
