"""Stores reports and answers receipts. Evidence is written here and never read back."""
import base64
import hashlib
import hmac
import json
import re
from typing import Annotated

from pydantic import BeforeValidator, StringConstraints

from tara.ai.signature import signature
from tara.core import flow
from tara.core.db import pack
from tara.core.text import mask, only_masks, tidy
from tara.core.web import Input, Refused, TOKEN, digest, limit, new_id, read_frame, read_identity, throttle

from .signals import Signals, clean, lenient

DAY = 86400
HOSTED = "hosted"
QUESTIONS = {
    "what_happened": ("Apa yang kamu lihat waktu itu terjadi?",
                      {"nothing": "Tidak terjadi apa-apa", "error": "Muncul pesan error", "wrong_data": "Datanya salah"}),
    "where": ("Di bagian mana masalahnya muncul?", {}),
    "when": ("Seberapa sering ini terjadi?",
             {"once": "Baru sekali", "always": "Setiap kali", "sometimes": "Kadang-kadang"}),
}
SHORT = "Tulis laporannya antara 3 dan 2.000 karakter."
MOVED = "Status laporan ini baru saja berubah. Lihat status terbarunya."
# No join to signals, jobs or proposals may ever be added here.
COLUMNS = """SELECT t.id,p.name AS site,t.message,t.masked,t.status,t.answer_kind,t.answer,n.body AS note,t.question,
    t.question_answer,t.test,t.created,t.updated,u.name AS contact_name
    FROM tickets t JOIN projects p ON p.id=t.project_id JOIN users u ON u.id=p.contact_id
    LEFT JOIN notes n ON n.id=t.note_id AND n.project_id=t.project_id"""

Token = Annotated[str, StringConstraints(max_length=2000)]
Secret = Annotated[str, StringConstraints(max_length=100)]


class Seen(Input):
    token: Token
    check: Secret | None = None


class Report(Input):
    token: Token
    nonce: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,64}$")]
    message: Annotated[str, StringConstraints(max_length=8000)]
    contact: Annotated[str, StringConstraints(max_length=120)] | None = None
    name: Annotated[str, StringConstraints(max_length=80)] | None = None
    signals: Annotated[Signals | None, BeforeValidator(lenient)] = None
    identity: Annotated[str, StringConstraints(max_length=8192)] | None = None
    test: bool = False


class Mine(Input):
    token: Token
    identity: Annotated[str, StringConstraints(max_length=8192)]


class Read(Input):
    receipt: Secret


class Answer(Read):
    answer: Annotated[str, StringConstraints(max_length=500)]


class Confirm(Read):
    works: bool
    detail: Annotated[str, StringConstraints(max_length=8000)] | None = None


class Reply(Read):
    body: Annotated[str, StringConstraints(max_length=8000)]


def project(db, site_key):
    """An unknown key and a disabled key look the same from outside."""
    row = db.execute("""SELECT id,org_id,name,sample,site_key,identity_secret,ticket_cap,capture_errors
                        FROM projects WHERE site_key=? AND key_active=1""", (site_key,)).fetchone()
    if not row:
        raise Refused(403, "Formulir laporan ini sedang tidak aktif.", "inactive")
    return row


def install(db, project_id, **values):
    """Record installation facts. Column names come from this module, never from a request."""
    names = list(values)
    db.execute(f"""INSERT INTO installs(project_id,{','.join(names)}) VALUES(?{',?' * len(names)})
                   ON CONFLICT(project_id) DO UPDATE SET {','.join(f'{n}=excluded.{n}' for n in names)}""",
               (project_id, *values.values()))


def refuse_origin(ctx, project_id, origin):
    now = ctx.clock()
    with ctx.db.read() as db:
        last = db.execute("SELECT refused_origin,refused_at FROM installs WHERE project_id=?", (project_id,)).fetchone()
    # Anyone can cause this record, so repeated hits cost one write a minute.
    if not last or last["refused_origin"] != origin or (last["refused_at"] or 0) < now - 60:
        with ctx.db.write() as db:
            install(db, project_id, refused_origin=origin, refused_at=now)


def seen(ctx, key, site_key, data, address):
    now = ctx.clock()
    with ctx.db.read() as db:
        site = project(db, site_key)
    origin = read_frame(key, data.token, site_key, now)
    throttle(ctx.db, "seen", site["id"] + "|" + address, 60, 60, now)
    with ctx.db.write() as db:
        row = db.execute("SELECT check_digest,check_expires FROM installs WHERE project_id=?", (site["id"],)).fetchone()
        checked = bool(data.check and origin != HOSTED and row and row["check_digest"] and row["check_expires"]
                       and row["check_expires"] > now and hmac.compare_digest(row["check_digest"], digest(data.check)))
        if origin != HOSTED:
            install(db, site["id"], script_at=now, origin_at=now, **({"checked_at": now} if checked else {}))
    return {"check": checked}


def receipt_for(key, project_id, nonce):
    """Only digests are stored, so a retry rebuilds the same receipt from the same nonce."""
    mark = hmac.new(key, f"receipt.{project_id}.{nonce}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mark).rstrip(b"=").decode()


def identify(site, value, now):
    """Return (sub, name), or (None, None). A bad identity never costs the reporter their report."""
    if value and site["identity_secret"]:
        try:
            return read_identity(site["identity_secret"], value, site["site_key"], now)
        except Refused:
            pass
    return None, None


def words(text, least, most, refusal):
    """Tidy and mask text from a reporter. Returns the text and what was masked."""
    text = tidy(text)
    if not least <= len(text) <= most:
        raise Refused(422, refusal)
    text, kinds = mask(text)
    if text and only_masks(text):
        raise Refused(422, "Setelah data pribadi disamarkan, tidak ada tulisan yang tersisa. "
                           "Ceritakan masalahnya dengan kata-katamu.")
    return text, kinds


def busy(wait, sentence):
    if wait:
        raise Refused(429, sentence, "limit", {"Retry-After": str(int(wait))})


def submit(ctx, key, site_key, data, address):
    now = ctx.clock()
    with ctx.db.read() as db:
        site = project(db, site_key)
    origin = read_frame(key, data.token, site_key, now)
    message, kinds = words(data.message, 3, 2000, SHORT)
    contact = tidy(data.contact or "", lines=False) or None
    typed = mask(tidy(data.name or "", lines=False))[0] or None
    sub, verified = identify(site, data.identity, now)
    # Signals and identity are refreshed when a form is reopened. They do not make a retry a new report.
    wanted = digest(pack([message, contact, typed, data.test]))
    receipt = receipt_for(key, site["id"], data.nonce)
    with ctx.db.write() as db:
        old = db.execute("SELECT id,input_hash,receipt FROM tickets WHERE project_id=? AND nonce=?",
                         (site["id"], data.nonce)).fetchone()
        if old:
            if old["input_hash"] != wanted or old["receipt"] != digest(receipt):
                raise Refused(409, "Laporan sebelumnya sudah terkirim. Kirim perubahan ini sebagai laporan baru.", "nonce")
            return {"receipt": receipt, "ticket": reporter_ticket(db, old["id"])}
        slow = "Terlalu banyak laporan dalam waktu singkat. Tunggu sebentar, lalu kirim lagi."
        busy(limit(db, "report-address", site["id"] + "|" + address, 10, 60, now), slow)
        busy(limit(db, "report-key", site["id"], 30, 60, now), slow)
        today = now - now % DAY
        count = db.execute("SELECT count(*) FROM tickets WHERE project_id=? AND created>=?",
                           (site["id"], today)).fetchone()[0]
        if count >= site["ticket_cap"]:
            busy(today + DAY - now + 1, "Situs ini sudah menerima banyak laporan hari ini. "
                                        "Coba lagi besok, atau hubungi petugasnya langsung.")
        ticket = new_id("TK")
        db.execute("""INSERT INTO tickets(id,org_id,project_id,nonce,input_hash,receipt,message,masked,reporter_sub,
                      reporter_name,contact,test,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (ticket, site["org_id"], site["id"], data.nonce, wanted, digest(receipt), message, pack(kinds), sub,
                    # Beside a verified account, a typed name would look verified too.
                    verified if sub else typed, contact, int(data.test), now, now))
        if data.signals:
            stored = clean(data.signals, technical=bool(site["capture_errors"]))
            # Known from the start, because staff may decide before triage has read the report.
            db.execute("INSERT INTO signals(ticket_id,page,data,signature) VALUES(?,?,?,?)",
                       (ticket, stored["page"] or None, pack(stored), signature(stored)))
        facts = {} if origin == HOSTED else {"report_at": now}
        if sub:
            facts["identity_at"] = now
        if facts:
            install(db, site["id"], **facts)
        flow.event(db, now, site["org_id"], "received",
                   "Laporan uji diterima." if data.test else "Laporan diterima.", ticket=ticket)
        if not data.test:
            flow.enqueue(db, now, "triage", ticket, site["org_id"], site["id"])
        return {"receipt": receipt, "ticket": reporter_ticket(db, ticket)}


def _view(db, row):
    """The only place that decides what a reporter may see."""
    replies = db.execute("""SELECT author,body,created FROM events WHERE ticket_id=? AND public=1
        AND author IN ('you','team') AND kind<>'confirmed' ORDER BY id""", (row["id"],)).fetchall()
    text = {"note": row["answer"] or row["note"], "staff": row["answer"]}.get(row["answer_kind"])
    if not text and row["status"] == "it" and replies and replies[-1]["author"] == "team":
        text = "Petugas sudah membalas. Lihat percakapan di bawah."
    elif not text:
        text = flow.ANSWERS.get(row["answer_kind"]) or flow.ANSWERS.get(row["status"]) or flow.ANSWERS["received"]
        text = text.replace("{contact}", row["contact_name"])
    question = None
    if row["status"] == "question" and row["question"] in QUESTIONS and row["question_answer"] is None:
        title, options = QUESTIONS[row["question"]]
        question = {"key": row["question"], "text": title,
                    "options": [{"value": v, "label": label} for v, label in options.items()]}
    return {"id": row["id"], "site": row["site"], "message": row["message"], "masked": json.loads(row["masked"]),
            "status": row["status"], "label": flow.LABELS[row["status"]], "answer": text,
            "contact_name": row["contact_name"], "question": question,
            "can_confirm": row["status"] in ("released", "unconfirmed"),
            "replies": [{"from": r["author"], "body": r["body"], "at": flow.iso(r["created"])} for r in replies],
            "test": bool(row["test"]), "created_at": flow.iso(row["created"]), "updated_at": flow.iso(row["updated"])}


def reporter_ticket(db, ticket_id):
    return _view(db, db.execute(COLUMNS + " WHERE t.id=?", (ticket_id,)).fetchone())


def mine(ctx, key, site_key, data, address):
    now = ctx.clock()
    with ctx.db.read() as db:
        site = project(db, site_key)
    read_frame(key, data.token, site_key, now)
    throttle(ctx.db, "mine", site["id"] + "|" + address, 30, 60, now)
    if not site["identity_secret"]:
        raise Refused(401, "Situs ini belum mengirim identitas pengguna.", "identity")
    sub, _ = read_identity(site["identity_secret"], data.identity, site_key, now)
    with ctx.db.read() as db:
        rows = db.execute(COLUMNS + " WHERE t.project_id=? AND t.reporter_sub=? ORDER BY t.created DESC,t.id LIMIT 20",
                          (site["id"], sub)).fetchall()
        keys = {r["id"]: r for r in db.execute(
            "SELECT id,nonce,receipt FROM tickets WHERE project_id=? AND reporter_sub=? ORDER BY created DESC,id LIMIT 20",
            (site["id"], sub))}
        found = []
        for row in rows:
            # The receipt lets this verified person open, answer and confirm their own report on another device.
            receipt = receipt_for(key, site["id"], keys[row["id"]]["nonce"])
            found.append({**_view(db, row),
                          "receipt": receipt if digest(receipt) == keys[row["id"]]["receipt"] else None})
        return found


def _held(db, receipt):
    if not re.fullmatch(TOKEN, receipt):
        return None
    return db.execute("""SELECT id,org_id,project_id,problem_id,status,question,question_answer,reporter_name
                         FROM tickets WHERE receipt=?""", (digest(receipt),)).fetchone()


def _missing(ctx, address):
    # Only wrong receipts are counted. A shared office address must not lock out people with a valid one.
    throttle(ctx.db, "receipt-miss", address, 20, 600, ctx.clock())
    raise Refused(404, "Laporan tidak ditemukan. Periksa lagi tautannya.")


def read(ctx, receipt, address):
    with ctx.db.read() as db:
        held = _held(db, receipt)
        if held:
            return reporter_ticket(db, held["id"])
    _missing(ctx, address)


def change(ctx, receipt, address, action):
    """Run one action for the holder of a receipt and return the new view."""
    now = ctx.clock()
    with ctx.db.write() as db:
        held = _held(db, receipt)
        if held:
            busy(limit(db, "receipt-write", held["id"], 30, 3600, now),
                 "Terlalu banyak kiriman untuk laporan ini. Coba lagi nanti.")
            action(db, now, held)
            return reporter_ticket(db, held["id"])
    _missing(ctx, address)


def _say(db, now, held, kind, body, public=True):
    flow.event(db, now, held["org_id"], kind, body, ticket=held["id"], actor=held["reporter_name"] or "Pelapor",
               author="you", public=public)


def answer(value):
    def act(db, now, held):
        if held["status"] != "question" or held["question"] not in QUESTIONS or held["question_answer"] is not None:
            raise Refused(409, MOVED, "state")
        options = QUESTIONS[held["question"]][1]
        if not value.strip():
            text = ""
        elif options:
            if value not in options:
                raise Refused(422, "Pilih salah satu jawaban yang tersedia.")
            text = options[value]
        else:
            text = words(value, 1, 120, "Tulis jawabannya paling banyak 120 karakter.")[0]
        db.execute("UPDATE tickets SET question_answer=?,asked=1 WHERE id=?", (text or None, held["id"]))
        flow.set_ticket(db, now, held["id"], "received")
        if text:
            _say(db, now, held, "answer", text)
        else:
            _say(db, now, held, "answer", "Pelapor melewati pertanyaan.", public=False)
        flow.enqueue(db, now, "triage", held["id"], held["org_id"], held["project_id"], data=pack({"asked": 1}))
    return act


def confirm(works, detail):
    text = words(detail, 0, 1000, "Tulis keterangannya paling banyak 1.000 karakter.")[0] if detail else None

    def act(db, now, held):
        try:
            flow.confirm(db, now, held, works, text or None)
        except flow.Conflict:
            raise Refused(409, MOVED, "state") from None
    return act


def reply(body):
    text = words(body, 1, 2000, "Tulis pesannya antara 1 dan 2.000 karakter.")[0]

    def act(db, now, held):
        flow.wrote(db, now, held, text)
    return act
