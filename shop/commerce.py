import argparse
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field, TypeAdapter, field_validator, model_validator

from .auth import Auth, Credentials, Input, Registration, Session, text_value


SKU = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,60}$")]
Price = Annotated[int, Field(gt=0, le=1_000_000_000)]
SHIPPING = {"pickup": 0, "regular": 20_000}
QA_DOMAIN = "qa.sela.invalid"


class Product(Input):
    id: SKU
    name: str
    category: str
    color: str
    price: Price
    stock: int = Field(ge=0, le=1_000_000)
    image: str
    tagline: str
    description: str
    specs: list[dict[str, str]]


class CartChange(Input):
    product_id: SKU
    quantity: int = Field(ge=0, le=10)


class FavoriteChange(Input):
    product_id: SKU
    saved: bool


class OrderItem(CartChange):
    quantity: int = Field(ge=1, le=10)
    price: Price


class Checkout(Input):
    request_id: str = Field(min_length=36, max_length=36)
    items: list[OrderItem] = Field(min_length=1, max_length=100)
    delivery: Literal["pickup", "regular"]
    recipient: str
    phone: str
    address: str

    @field_validator("request_id")
    @classmethod
    def valid_id(cls, value):
        try:
            canonical = str(UUID(value))
        except ValueError:
            raise HTTPException(422, "Nomor permintaan tidak valid.") from None
        if value.lower() != canonical:
            raise HTTPException(422, "Nomor permintaan tidak valid.")
        return canonical

    @field_validator("recipient")
    @classmethod
    def valid_recipient(cls, value):
        return text_value(value, 2, 100, "Isi nama penerima dengan 2 sampai 100 karakter.")

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value):
        digits = re.sub(r"[- ()]", "", value)
        if len(value) > 32 or not re.fullmatch(r"\+?[0-9]{8,15}", digits):
            raise HTTPException(422, "Isi nomor telepon dengan 8 sampai 15 angka.")
        return digits

    @model_validator(mode="after")
    def validate_order(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise HTTPException(422, "Produk yang sama hanya boleh muncul sekali.")
        if self.delivery == "regular":
            self.address = text_value(self.address, 8, 300, "Lengkapi alamat pengiriman dengan 8 sampai 300 karakter.")
        else:
            self.address = ""
        return self

    def fingerprint(self):
        data = self.model_dump()
        data["items"].sort(key=lambda row: row["product_id"])
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).digest()


class ShopError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def connection(path, *, write=False):
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def _catalog(catalog):
    if catalog is None:
        catalog = Path(__file__).with_name("catalog.json")
    if isinstance(catalog, (str, Path)):
        catalog = json.loads(Path(catalog).read_text(encoding="utf-8-sig"))
    products = TypeAdapter(list[Product]).validate_python(catalog)
    if not products or len({p.id for p in products}) != len(products):
        raise ValueError("The catalog requires distinct product IDs")
    return products


def _account(session):
    if session.user is None:
        raise HTTPException(401, "Masuk untuk mengakses pesanan.")


def _stock_error():
    return HTTPException(409, "Stok sudah berubah. Periksa kembali jumlah barang di keranjang.")


def _snapshot(db, owner, order_id):
    row = db.execute("SELECT * FROM orders WHERE owner=? AND id=?", (owner, order_id)).fetchone()
    if row is None:
        raise ShopError("SCOPE_DENIED")
    events = db.execute(
        "SELECT revision,status,at FROM order_events WHERE order_id=? ORDER BY revision",
        (order_id,),
    ).fetchall()
    if (not events or len(events) != row["revision"] or events[-1]["status"] != row["status"]
            or any(event["revision"] != i for i, event in enumerate(events, start=1))
            or any(prev["at"] > event["at"] for prev, event in zip(events, events[1:]))):
        raise ShopError("HISTORY_CONFLICT")
    return row, events


def _customer_snapshot(db, owner, order_id):
    try:
        return _snapshot(db, owner, order_id)
    except ShopError as error:
        if error.code == "HISTORY_CONFLICT":
            raise HTTPException(409, "Riwayat pesanan belum cocok. Laporkan kendala situs agar tim IT bisa memeriksanya.") from None
        raise HTTPException(404, "Pesanan tidak ditemukan.") from None


def _customer_order(db, owner, order_id):
    row, events = _customer_snapshot(db, owner, order_id)
    order = {key: row[key] for key in ("id", "delivery", "recipient", "phone", "address", "shipping", "total")}
    order["created_at"] = iso(row["created"])
    order["status"] = events[-1]["status"]
    items = db.execute(
        """SELECT product_id,name,image,price,quantity FROM order_items WHERE order_id=? ORDER BY rowid""",
        (order_id,),
    )
    order["items"] = [dict(item) for item in items]
    order["history"] = [{"status": event["status"], "at": iso(event["at"])} for event in events]
    return order


def _transition(db, order, status, now):
    ref = order["id"]
    revision = order["revision"] + 1
    db.execute("UPDATE orders SET status=?,revision=? WHERE id=?", (status, revision, ref))
    db.execute("INSERT INTO order_events VALUES(?,?,?,?)", (ref, revision, status, now))


def _checkout(db, owner, data, now):
    fingerprint = data.fingerprint()
    prior = db.execute("SELECT id,fingerprint FROM orders WHERE owner=? AND request_id=?",
                       (owner, data.request_id)).fetchone()
    if prior:
        if prior["fingerprint"] != fingerprint:
            raise HTTPException(409, "Nomor permintaan sudah digunakan untuk pesanan lain.")
        return _customer_order(db, owner, prior["id"])

    rows = db.execute(
        """SELECT p.id,p.details,p.stock,p.price,p.active,c.quantity
           FROM cart c JOIN products p ON c.product_id=p.id WHERE c.owner=? AND p.active=1 ORDER BY c.rowid""",
        (owner,),
    ).fetchall()
    expected = {line.product_id: line.quantity for line in data.items}
    if expected != {item["id"]: item["quantity"] for item in rows}:
        raise HTTPException(409, "Isi keranjang berubah. Periksa kembali pesananmu.")
    prices = {line.product_id: line.price for line in data.items}
    for row in rows:
        if not row["active"] or row["stock"] < row["quantity"]:
            raise _stock_error()
        if row["price"] != prices[row["id"]]:
            raise HTTPException(409, "Harga berubah. Periksa kembali total pesanan.")

    shipping = SHIPPING[data.delivery]
    total = shipping + sum(item["price"] * item["quantity"] for item in rows)
    ref = "SL-" + secrets.token_hex(5).upper()
    db.execute(
        """INSERT INTO orders(id,owner,request_id,fingerprint,created,recipient,phone,address,
                              delivery,shipping,total,revision,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,1,'processing')""",
        (ref, owner, data.request_id, fingerprint, now, data.recipient, data.phone,
         data.address, data.delivery, shipping, total),
    )
    for row in rows:
        result = db.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=? AND active=1",
                            (row["quantity"], row["id"], row["quantity"]))
        if result.rowcount != 1:
            raise _stock_error()
        info = json.loads(row["details"])
        db.execute("INSERT INTO order_items VALUES(?,?,?,?,?,?)",
                   (ref, row["id"], row["quantity"], row["price"], info["name"], info["image"]))
    db.execute("INSERT INTO order_events VALUES(?,1,'processing',?)", (ref, now))
    db.executemany("DELETE FROM cart WHERE owner=? AND product_id=?", [(owner, row["id"]) for row in rows])
    return _customer_order(db, owner, ref)


def _change_order(db, owner, order_id, target, now):
    current, events = _customer_snapshot(db, owner, order_id)
    if target == "cancelled":
        if current["status"] != "processing":
            raise HTTPException(409, "Pesanan sudah berubah dan tidak bisa dibatalkan.")
        for line in db.execute("SELECT product_id,quantity FROM order_items WHERE order_id=?", (order_id,)):
            db.execute("UPDATE products SET stock=stock+? WHERE id=?", (line["quantity"], line["product_id"]))
    elif target == "received":
        if current["status"] not in ("ready", "shipped"):
            raise HTTPException(409, "Periksa status pesanan sebelum mengonfirmasi penerimaan.")
    else:
        raise ValueError("Unknown customer action")
    _transition(db, current, target, max(now, events[-1]["at"]))
    return _customer_order(db, owner, order_id)


class Commerce:
    def __init__(self, path, catalog=None, *, secure=False, clock=time.time):
        products = _catalog(catalog)
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] > 2:
                raise RuntimeError("Store database is newer than this application")
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        with self.connect(write=True) as db:
            db.execute("UPDATE products SET active=0")
            for index, product in enumerate(products):
                # A catalog update changes the offer. Only fulfillment changes existing inventory.
                details = product.model_dump_json(exclude={"price", "stock"})
                db.execute(
                    """INSERT INTO products VALUES(?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET
                       details=excluded.details, price=excluded.price, position=excluded.position, active=1""",
                    (product.id, details, product.price, product.stock, index),
                )
        self.auth = Auth(self.connect, clock, secure)
        self.router = self._router()

    def connect(self, *, write=False):
        return connection(self.path, write=write)

    def session(self, request: Request) -> Session:
        return self.auth.session(request)

    def products(self):
        with self.connect() as db:
            rows = db.execute("SELECT details,stock,price FROM products WHERE active=1 ORDER BY position")
            return [{**json.loads(r["details"]), "price": r["price"], "stock": r["stock"]} for r in rows]

    def state(self, session):
        with self.connect() as db:
            self.auth.require_current(db, session)
            # A temporarily unlisted item stays saved without blocking checkout of the visible items.
            cart = db.execute(
                """SELECT c.product_id,c.quantity FROM cart c JOIN products p ON c.product_id=p.id
                   WHERE c.owner=? AND p.active=1 ORDER BY c.rowid""", (session.owner,))
            favorites = db.execute(
                """SELECT f.product_id FROM favorites f JOIN products p ON f.product_id=p.id
                   WHERE f.owner=? AND p.active=1 ORDER BY f.rowid""", (session.owner,))
            return {"user": session.user, "csrf": session.csrf, "cart": [dict(row) for row in cart],
                    "favorites": [row["product_id"] for row in favorites]}

    def _save_selection(self, session, change):
        owner, sku = session.owner, change.product_id
        with self.connect(write=True) as db:
            self.auth.require_current(db, session)
            product = db.execute("SELECT stock,active FROM products WHERE id=?", (sku,)).fetchone()
            if not product:
                raise HTTPException(404, "Produk tidak ditemukan.")
            if isinstance(change, CartChange):
                if change.quantity == 0:
                    db.execute("DELETE FROM cart WHERE owner=? AND product_id=?", (owner, sku))
                elif change.quantity > product["stock"] or not product["active"]:
                    raise _stock_error()
                else:
                    db.execute(
                        """INSERT INTO cart VALUES(?,?,?)
                           ON CONFLICT(owner,product_id) DO UPDATE SET quantity=excluded.quantity""",
                        (owner, sku, change.quantity),
                    )
            elif change.saved:
                if not product["active"]:
                    raise HTTPException(404, "Produk tidak lagi tersedia.")
                db.execute("INSERT OR IGNORE INTO favorites VALUES(?,?)", (owner, sku))
            else:
                db.execute("DELETE FROM favorites WHERE owner=? AND product_id=?", (owner, sku))
        return self.state(session)

    def observe(self, owner, order_id):
        with self.connect() as db:
            try:
                order, events = _snapshot(db, owner, order_id)
            except ShopError as error:
                if error.code != "HISTORY_CONFLICT":
                    raise
                return {"service": "orders", "signal": "CONFLICT",
                        "observation": "Riwayat tidak cocok dengan pesanan. Pembacaan dan perubahan diblokir."}
        return {"service": "orders", "signal": "IN_SYNC", "revision": order["revision"],
                "status": events[-1]["status"], "delivery": order["delivery"],
                "observation": "Status dan riwayat sesuai pada pembacaan server."}

    def cart_limit(self, owner, product_id=None, *, increase=False):
        """Explain a disabled control only when the product or basket is unambiguous."""
        with self.connect() as db:
            rows = db.execute(
                """SELECT p.details,p.stock,coalesce(c.quantity,0) AS quantity
                   FROM products p LEFT JOIN cart c ON c.product_id=p.id AND c.owner=?
                   WHERE p.active=1 AND (p.id=? OR (? IS NULL AND c.owner IS NOT NULL))""",
                (owner, product_id, product_id),
            ).fetchall()
        if increase and len(rows) > 1:
            return
        for row in rows:
            stock, quantity = row["stock"], row["quantity"]
            if not stock or quantity > stock or (increase and quantity >= min(stock, 10)):
                return {"name": json.loads(row["details"])["name"], "available": stock, "quantity": quantity}

    def _router(self):
        router = APIRouter(prefix="/api")

        @router.get("/products")
        def products(q: str = Query(default="", max_length=80)):
            terms = q.casefold().split()
            result = []
            for item in self.products():
                labels = " ".join(item[k] for k in ("name", "category", "color", "tagline")).casefold()
                if all(word in labels for word in terms):
                    result.append(item)
            return result

        @router.get("/state")
        def state(request: Request, response: Response):
            return self.state(self.auth.session(request, bootstrap=response))

        @router.post("/register")
        def register(request: Request, response: Response, data: Registration):
            return self.state(self.auth.authenticate(request, response, data))

        @router.post("/login")
        def login(request: Request, response: Response, data: Credentials):
            return self.state(self.auth.authenticate(request, response, data))

        @router.post("/logout")
        def logout(request: Request, response: Response, data: Input):
            return self.state(self.auth.logout(request, response))

        @router.put("/cart")
        def cart(request: Request, data: CartChange):
            return self._save_selection(self.session(request), data)

        @router.put("/favorites")
        def favorites(request: Request, data: FavoriteChange):
            return self._save_selection(self.session(request), data)

        @router.post("/orders")
        def checkout(request: Request, data: Checkout):
            session = self.session(request)
            _account(session)
            self.auth.limit("checkout", session.owner, 30, seconds=60)
            with self.connect(write=True) as db:
                self.auth.require_current(db, session)
                return _checkout(db, session.owner, data, self.clock())

        @router.get("/orders")
        def orders(request: Request):
            session = self.session(request)
            _account(session)
            with self.connect() as db:
                self.auth.require_current(db, session)
                rows = db.execute("SELECT id FROM orders WHERE owner=? ORDER BY created DESC,rowid DESC",
                                  (session.owner,))
                return [_customer_order(db, session.owner, row["id"]) for row in rows]

        @router.get("/orders/{order_id}")
        def order(request: Request, order_id: str):
            session = self.session(request)
            _account(session)
            with self.connect() as db:
                self.auth.require_current(db, session)
                return _customer_order(db, session.owner, order_id)

        def transition(request, order_id, status):
            session = self.session(request)
            _account(session)
            with self.connect(write=True) as db:
                self.auth.require_current(db, session)
                return _change_order(db, session.owner, order_id, status, self.clock())

        @router.post("/orders/{order_id}/cancel")
        def cancel(request: Request, order_id: str, data: Input):
            return transition(request, order_id, "cancelled")

        @router.post("/orders/{order_id}/receive")
        def receive(request: Request, order_id: str, data: Input):
            return transition(request, order_id, "received")

        return router


def advance(path, order_id, *, qa=False):
    """Advance one reservation through the private fulfillment command."""
    if not Path(path).is_file():
        raise ShopError("STORE_NOT_FOUND")
    with connection(path, write=True) as db:
        row = db.execute(
            """SELECT o.owner,c.email FROM orders o JOIN customers c ON o.owner=c.id WHERE o.id=?""",
            (order_id,),
        ).fetchone()
        if not row:
            raise ShopError("NOT_FOUND")
        if qa and row["email"].partition("@")[2] != QA_DOMAIN:
            raise ShopError("QA_ACCOUNT_REQUIRED")
        row, events = _snapshot(db, row["owner"], order_id)
        if row["status"] != "processing":
            raise ShopError("ORDER_ALREADY_ADVANCED")
        status = "ready" if row["delivery"] == "pickup" else "shipped"
        _transition(db, row, status, max(time.time(), events[-1]["at"]))
        return {"id": order_id, "status": status}


def main():
    parser = argparse.ArgumentParser(description="Advance one Sela reservation.")
    parser.add_argument("--db", type=Path, required=True)
    command = parser.add_subparsers(required=True).add_parser("advance")
    command.add_argument("order_id")
    command.add_argument("--qa", action="store_true", help="Require an account in the private QA domain")
    args = parser.parse_args()
    try:
        result = advance(args.db, args.order_id, qa=args.qa)
    except ShopError as error:
        parser.error(error.code)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
