"""Private technical reports for the Sela storefront and its existing Jira queue."""

import hashlib
import json
import logging
import re
import sqlite3
import uuid
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, field_validator

from backend.gateway import ModelError
from .auth import Input
from .commerce import ShopError, connection, iso
from .triage import CANNOT_CONFIRM, PRIVACY, PROTECTED, check_stock, intake_error, recommend, scrub

LOG = logging.getLogger("sela")
PAGES = Literal["home", "catalog", "product", "favorites", "cart", "checkout", "orders", "order",
                "account", "help"]
NOT_FOUND = "Laporan tidak ditemukan."
REVIEW = "Laporanmu sudah masuk ke tim IT. Kamu bisa melihat tanggapannya di riwayat laporan."


class Report(Input):
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    message: str = Field(min_length=1, max_length=800)
    page: PAGES
    order_id: str | None = Field(default=None, max_length=48)
    product_id: str | None = Field(default=None, max_length=50)
    reply_to: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @field_validator("message")
    @classmethod
    def clean(cls, value):
        value = scrub(value)
        if not value or re.search(r"[\x00-\x08\x0e-\x1f\x7f\ud800-\udfff]", value):
            raise HTTPException(422, "Ceritakan kendala yang terjadi di situs Sela.")
        return value


def message(author, text):
    return {"author": author, "text": text}


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def row_for(db, cid, session):
    row = db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    if not row or row["owner"] not in session.owners:
        raise HTTPException(404, NOT_FOUND)
    return row


class HelpDesk:
    def __init__(self, settings, shop, jira, *, gateway=None):
        self.settings, self.shop, self.jira, self.gateway = settings, shop, jira, gateway
        self.path = settings.tickets
        self.clock = shop.clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, page TEXT NOT NULL, order_id TEXT, product_id TEXT,
                    status TEXT NOT NULL, messages TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
                    lease REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, incident TEXT,
                    evidence TEXT, proposed TEXT, operation TEXT, reason TEXT, checks TEXT);
                CREATE INDEX IF NOT EXISTS desk_owner ON conversations(owner,updated);
                CREATE INDEX IF NOT EXISTS desk_pending ON conversations(status,lease);
                CREATE TABLE IF NOT EXISTS submissions (
                    owner TEXT NOT NULL, nonce TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    id TEXT NOT NULL REFERENCES conversations(id), created REAL NOT NULL, PRIMARY KEY(owner,nonce));
                CREATE INDEX IF NOT EXISTS desk_quota ON submissions(created,owner);
                CREATE TABLE IF NOT EXISTS incidents (
                    signature TEXT NOT NULL, id TEXT PRIMARY KEY, opened REAL NOT NULL, completed REAL);
                CREATE UNIQUE INDEX IF NOT EXISTS desk_active ON incidents(signature) WHERE completed IS NULL;
            """)
        self.router = self._router()

    def public(self, row):
        texts = json.loads(row["messages"])
        key = None
        if row["incident"]:
            state = self.jira.status(row["incident"])
            if state["state"] == "sent":
                key = state["key"]
                if state["status_category"] == "done":
                    texts.append(message("tara", "Tim pengembang menandai perbaikan selesai. Coba buka kembali halaman itu."))
                else:
                    texts.append(message("tara", "Laporan teknis sudah diterima tim pengembang."))
        return {**{k: row[k] for k in ("id", "status", "page", "order_id", "product_id")},
                "messages": texts, "created_at": iso(row["created"]), "updated_at": iso(row["updated"]),
                "jira_key": key}

    def _router(self):
        router = APIRouter(prefix="/api/help")

        @router.post("")
        def new(request: Request, data: Report):
            session = self.shop.session(request)
            return self.submit(session, data)

        @router.get("")
        def history(request: Request):
            session = self.shop.session(request)
            with connection(self.path) as db:
                marks = ",".join("?" for _ in session.owners)
                rows = db.execute(f"""SELECT * FROM conversations WHERE owner IN ({marks})
                                      ORDER BY updated DESC, rowid DESC LIMIT 50""", session.owners).fetchall()
            return [self.public(row) for row in rows]

        @router.get("/{cid}")
        def read(request: Request, cid: str):
            session = self.shop.session(request)
            with connection(self.path) as db:
                return self.public(row_for(db, cid, session))
        return router

    def product(self, product_id):
        if product_id:
            return next((v for v in self.shop.products() if v["id"] == product_id), None)

    def submit(self, session, data):
        if not data.reply_to:
            if data.product_id is not None and (data.page != "product" or not data.product_id):
                raise HTTPException(422, "Laporkan kendala dari halaman produk yang dimaksud.")
            if data.order_id is not None and not data.order_id:
                raise HTTPException(422, "Pilih pesanan dahulu.")
            if data.order_id:
                if data.page != "order" or not session.user:
                    raise HTTPException(404, "Pesanan tidak ditemukan.")
                try:
                    self.shop.observe(session.owner, data.order_id)
                except ShopError:
                    raise HTTPException(404, "Pesanan tidak ditemukan.") from None
            if data.product_id and not self.product(data.product_id):
                raise HTTPException(404, "Produk tidak ditemukan.")
        now = self.clock()
        fingerprint = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
        with connection(self.path, write=True) as db:
            marks = ",".join("?" for _ in session.owners)
            prior = db.execute(f"SELECT * FROM submissions WHERE owner IN ({marks}) AND nonce=?",
                               (*session.owners, data.request_id)).fetchone()
            if prior:
                if prior["fingerprint"] != fingerprint:
                    raise HTTPException(409, "Permintaan berbeda. Buat laporan baru.")
                return self.public(row_for(db, prior["id"], session))
            total, personal = db.execute("""SELECT count(*), coalesce(sum(owner=?),0)
                FROM submissions WHERE created>?""", (session.owner, now - 60)).fetchone()
            if personal >= 12 or total >= 100:
                raise HTTPException(429, "Banyak laporan baru. Tunggu sebentar lalu kirim lagi.")
            if error := intake_error(data.message):
                raise HTTPException(422, error)
            entry = message("user", data.message)
            if data.reply_to:
                cid = data.reply_to
                row = row_for(db, cid, session)
                if row["status"] != "question":
                    raise HTTPException(409, "Laporan ini sudah diproses. Buat laporan baru.")
                if any(getattr(data, field) != row[field] for field in ("page", "order_id", "product_id")):
                    raise HTTPException(409, "Lanjutkan laporan dari halaman semula.")
                lines = json.loads(row["messages"]) + [entry]
                db.execute("""UPDATE conversations SET messages=?,status='checking',updated=?,attempts=0,
                            lease=0,reason=NULL WHERE id=?""", (encode(lines), now, cid))
            else:
                cid = uuid.uuid4().hex
                db.execute("""INSERT INTO conversations
                              (id,owner,page,order_id,product_id,status,messages,created,updated)
                              VALUES (?,?,?,?,?,'checking',?,?,?)""",
                           (cid, session.owner, data.page, data.order_id, data.product_id, encode([entry]), now, now))
            db.execute("INSERT INTO submissions VALUES(?,?,?,?,?)",
                       (session.owner, data.request_id, fingerprint, cid, now))
            return self.public(row_for(db, cid, session))

    def claim(self):
        now = self.clock()
        with connection(self.path) as db:
            if not db.execute("""SELECT 1 FROM conversations WHERE status='checking'
                                 AND lease<=? LIMIT 1""", (now,)).fetchone():
                return
        with connection(self.path, write=True) as db:
            row = db.execute("""UPDATE conversations SET lease=?,attempts=attempts+1
                WHERE id=(SELECT id FROM conversations WHERE status='checking' AND lease<=?
                ORDER BY updated,rowid LIMIT 1) RETURNING *""", (now+65, now)).fetchone()
        return dict(row) if row else None

    def save(self, row):
        with connection(self.path, write=True) as db:
            updated = db.execute("""UPDATE conversations SET status=:status,updated=:updated,messages=:messages,
                reason=:reason,lease=0,evidence=:evidence,proposed=:proposed,operation=:operation,
                checks=:checks,incident=:incident WHERE id=:id AND attempts=:attempts AND status='checking'
                AND lease=:lease""", row)
            if updated.rowcount != 1:
                raise RuntimeError("Expired conversation claim")

    def process_one(self):
        row = self.claim()
        if row is None:
            return False
        try:
            if row["attempts"] > 2:
                outcome = ("review", CANNOT_CONFIRM, "INTERRUPTED")
            else:
                outcome = self.investigate(row)
        except (ModelError, ShopError) as exc:
            outcome = ("review", CANNOT_CONFIRM, exc.code)
        except Exception as exc:
            LOG.warning("Review required for a report (%s)", type(exc).__name__)
            outcome = ("review", CANNOT_CONFIRM, "INTERNAL")
        status, text, reason = outcome
        row.update(status=status, updated=self.clock(), reason=reason,
                   messages=encode(json.loads(row["messages"]) + [message("tara", text)]))
        self.save(row)
        return True

    def investigate(self, row):
        lines = [m["text"].lower() for m in json.loads(row["messages"]) if m["author"] == "user"]
        text = " ".join(lines)
        if row["operation"]:
            return "review", CANNOT_CONFIRM, "LEGACY_OPERATION"
        if error := intake_error(lines[-1]):
            return "answered", error, "OUT_OF_SCOPE"
        if "[disamarkan]" in text:
            return "answered", PRIVACY, "REDACTED"
        if PROTECTED.search(text):
            return "review", REVIEW, "HUMAN_ONLY"

        order, owner, page = row["order_id"], row["owner"], row["page"]
        info = self.shop.observe(owner, order) if order else None
        row["evidence"] = encode(info) if info else None
        if info and info["signal"] == "CONFLICT":
            return "review", "Catatan pesanan belum cocok. " + REVIEW, "HISTORY_CONFLICT"

        stock = check_stock(text, page, self.product(row["product_id"]), self.shop, owner)
        if stock:
            explanation, limits = stock
            row["evidence"] = encode({"service": "inventory", **limits})
            return "answered", explanation, "CHECKED_STOCK"

        if len(lines) > 1:
            return "review", REVIEW, "NEEDS_REVIEW"
        plan = recommend(text, page, info, self.gateway)
        row["proposed"] = plan.model_dump_json()
        if plan.next_step == "ASK":
            prompt = {
                "order": "Bagian mana yang bermasalah saat kamu membuka rincian pesanan ini?",
                "checkout": "Apa yang muncul setelah kamu menekan tombol Buat pesanan?",
                "cart": "Saat kamu mengubah isi keranjang, apa yang terlihat di layar?",
                "account": "Di langkah mana kamu terhenti, dan apa yang tampil di layar?",
                "product": "Apa yang terjadi saat kamu membuka atau memilih produk ini?",
            }.get(page, "Tadi kamu mencoba apa, dan apa yang muncul di layar?")
            return "question", prompt, "ONE_QUESTION"
        return "review", REVIEW, "NEEDS_REVIEW"
