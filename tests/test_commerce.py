import asyncio
import json
import secrets
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, Request

from shop.auth import COOKIE, MAX_AGE
from shop.commerce import Commerce, ShopError, advance


ROOT = Path(__file__).parents[1]


def catalog(stock=12):
    products = json.loads((ROOT / "shop/catalog.json").read_text(encoding="utf-8-sig"))
    return [dict(item, stock=stock) for item in products if item["id"] in {"aruna", "embun"}]


def credentials(qa=False):
    domain = "qa.sela.invalid" if qa else "example.invalid"
    return {"name": "Sari", "email": f"{secrets.token_hex(10)}@{domain}",
            "password": secrets.token_urlsafe(20)}


class Browser:
    def __init__(self, shop, *, bootstrap=True):
        app = FastAPI()
        app.include_router(shop.router)

        @app.get("/api/test-owners")
        def owners(request: Request):
            return list(shop.session(request).owners)

        self.shop = shop
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test")
        self.csrf = ""
        if bootstrap:
            self.send("GET", "state")

    def send(self, method, path, body=None, *, status=200, headers=None):
        response = asyncio.run(self.client.request(method, "/api/" + path, json=body,
                               headers={"X-CSRF-Token": self.csrf, **(headers or {})}))
        assert response.status_code == status, (method, path, response.status_code)
        payload = response.json()
        if isinstance(payload, dict) and "csrf" in payload:
            self.csrf = payload["csrf"]
        return payload

    def register(self, data=None, *, qa=False):
        self.data = data or credentials(qa)
        return self.send("POST", "register", self.data)

    def login(self, data):
        return self.send("POST", "login", {"email": data["email"], "password": data["password"]})

    def select(self, qty=1, product="aruna"):
        return self.send("PUT", "cart", {"product_id": product, "quantity": qty})

    def checkout_data(self, delivery="regular"):
        prices = {p["id"]: p["price"] for p in self.send("GET", "products")}
        cart = self.send("GET", "state")["cart"]
        return {"request_id": str(uuid4()),
                "items": [dict(item, price=prices[item["product_id"]]) for item in cart],
                "delivery": delivery, "phone": "+62 81-0000-0123",
                "address": "Jl. Uji 18, Bandung" if delivery == "regular" else "",
                "recipient": "Sari Dewi"}

    def buy(self, delivery="regular", qty=1):
        self.select(qty)
        return self.send("POST", "orders", self.checkout_data(delivery))

    def other_tab(self):
        tab = Browser(self.shop, bootstrap=False)
        tab.client.cookies.update(self.client.cookies)
        tab.csrf = self.csrf
        return tab

    @property
    def owner(self):
        return self.send("GET", "test-owners")[0]


@pytest.fixture
def shop(tmp_path):
    return Commerce(tmp_path / "store.db", catalog(), secure=True)


@pytest.fixture
def buyer(shop):
    client = Browser(shop)
    client.register()
    return client


def test_catalog_search_and_guest_favorites_survive_refresh(shop):
    client = Browser(shop)
    assert client.send("GET", "products") == catalog()
    assert client.send("GET", "products?q=ARUNA+lampu") == catalog()[:1]
    assert client.send("GET", "products?q=no-such-product") == []
    save = {"product_id": "aruna", "saved": True}
    for _ in range(2):
        assert client.send("PUT", "favorites", save)["favorites"] == ["aruna"]
    state = client.select(3)
    assert state == client.other_tab().send("GET", "state")
    assert state["user"] is None and state["cart"] == [{"product_id": "aruna", "quantity": 3}]
    assert Browser(shop).send("GET", "state")["cart"] == []
    assert not client.select(0)["cart"]
    assert not client.send("PUT", "favorites", dict(save, saved=False))["favorites"]
    client.send("PUT", "cart", {"product_id": "missing", "quantity": 1}, status=404)
    client.send("PUT", "favorites", dict(save, saved=1), status=422)
    for invalid in (-1, 11, 2.0, True, "3"):
        client.send("PUT", "cart", {"product_id": "aruna", "quantity": invalid}, status=422)


def test_guest_cannot_access_orders_or_fulfillment(shop):
    guest = Browser(shop)
    guest.select()
    guest.send("POST", "orders", guest.checkout_data(), status=401)
    guest.send("GET", "orders", status=401)
    guest.send("GET", "orders/other", status=401)
    guest.send("POST", "orders/other/cancel", {}, status=401)
    for action in ("advance", "ship", "resync", "fault", "reset"):
        guest.send("POST", f"orders/other/{action}", {}, status=404)
    assert guest.send("GET", "state")["cart"]


def test_session_cookie_and_csrf_are_rotated_on_register_logout_and_login(shop):
    client = Browser(shop)
    cookie = next(iter(client.client.cookies.jar))
    assert cookie.name == COOKIE and cookie.secure and cookie.path == "/"
    assert cookie.has_nonstandard_attr("HttpOnly") and cookie.get_nonstandard_attr("SameSite") == "lax"
    guest = client.other_tab()
    original_owner = guest.owner
    guest_cart = client.select(2)
    client.send("PUT", "favorites", {"product_id": "aruna", "saved": True})
    details = credentials()
    state = client.register(details)
    assert state["cart"] == guest_cart["cart"] and state["favorites"] == ["aruna"]
    assert state["user"] == {"name": details["name"], "email": details["email"]}
    assert client.csrf != guest.csrf and client.client.cookies[COOKIE] != guest.client.cookies[COOKIE]
    assert original_owner in client.send("GET", "test-owners")[1:]
    guest.send("PUT", "cart", {"product_id": "aruna", "quantity": 0}, status=401)
    client.send("POST", "logout", {}, status=403, headers={"X-CSRF-Token": guest.csrf})
    logged_in = client.other_tab()
    fresh = client.send("POST", "logout", {})
    assert fresh["user"] is None and not fresh["cart"] and not fresh["favorites"]
    assert fresh["csrf"] != logged_in.csrf
    logged_in.send("GET", "orders", status=401)
    client.select(9)
    client.send("PUT", "favorites", {"product_id": "aruna", "saved": True})
    client.send("PUT", "favorites", {"product_id": "embun", "saved": True})
    guest_tab = client.other_tab()
    merged = client.login(details)
    assert merged["cart"] == [{"product_id": "aruna", "quantity": 10}]
    assert set(merged["favorites"]) == {"aruna", "embun"}
    assert guest_tab.csrf != client.csrf and guest_tab.client.cookies[COOKIE] != client.client.cookies[COOKIE]
    guest_tab.send("GET", "orders", status=401)


def test_session_is_required_for_mutations_and_csrf_is_session_scoped(shop):
    no_session = Browser(shop, bootstrap=False)
    no_session.send("POST", "register", credentials(), status=401)
    client = Browser(shop)
    for headers in ({"X-CSRF-Token": ""}, {"X-CSRF-Token": Browser(shop).csrf},
                    {"Origin": "https://other.invalid"}, {"Origin": "http://test"},
                    {"Origin": "https://test/path"}, {"Sec-Fetch-Site": "cross-site"}):
        client.send("PUT", "cart", {"product_id": "aruna", "quantity": 1}, headers=headers, status=403)
    assert client.send("GET", "state")["cart"] == []
    client.send("PUT", "cart", {"product_id": "aruna", "quantity": 1}, headers={"Origin": "https://test"})
    client.send("POST", "register", credentials(), headers={"X-CSRF-Token": "old"}, status=403)


def test_session_expiration_does_not_migrate_private_state_to_fresh_guest(tmp_path):
    clock = [time.time()]
    shop = Commerce(tmp_path / "test.db", catalog(), clock=lambda: clock[0])
    client = Browser(shop)
    client.register()
    client.select()
    old = client.csrf
    clock[0] += MAX_AGE + 1
    client.send("GET", "orders", status=401)
    assert client.send("GET", "state") == {"csrf": client.csrf, "user": None, "cart": [], "favorites": []}
    assert old != client.csrf
    assert client.login(client.data)["cart"] == [{"product_id": "aruna", "quantity": 1}]


def test_account_credentials_are_normalized_salted_and_never_stored_directly(shop):
    first, second = Browser(shop), Browser(shop)
    details = credentials()
    details["password"] = " " + details["password"] + " "
    registered = first.register(dict(details, email="  " + details["email"].upper() + "  "))
    assert registered["user"]["email"] == details["email"]
    second.send("POST", "register", details, status=409)
    second.register(dict(credentials(), password=details["password"]))
    with shop.connect() as db:
        saved = db.execute("SELECT salt,password_hash FROM customers WHERE email IS NOT NULL").fetchall()
        assert len(saved) == 2 and saved[0]["salt"] != saved[1]["salt"]
        assert saved[0]["password_hash"] != saved[1]["password_hash"]
        assert all(len(row["salt"]) == 16 and len(row["password_hash"]) == 32 for row in saved)
        assert not db.execute("SELECT * FROM sessions WHERE digest=?", (first.client.cookies[COOKIE],)).fetchall()
    first.send("POST", "logout", {})
    wrong = {"email": details["email"], "password": details["password"].strip()}
    error = first.send("POST", "login", wrong, status=401)
    assert first.send("POST", "login", dict(wrong, email=credentials()["email"]), status=401) == error
    assert first.login(details)["user"] == registered["user"]
    first.send("POST", "register", credentials(), status=409)
    for path in shop.path.parent.glob("store.db*"):
        assert details["password"].encode() not in path.read_bytes()


def test_signup_rejects_incorrect_fields(shop):
    client = Browser(shop)
    for changes in ({"name": "   "}, {"name": "A\x00B"}, {"name": "s" * 81},
                    {"email": "not-an-email"}, {"email": "person@@example.invalid"},
                    {"email": "user.123@bad..example"}, {"password": " " * 11},
                    {"password": secrets.token_hex(4)}, {"password": secrets.token_hex(65)},
                    {"admin": True}):
        client.send("POST", "register", dict(credentials(), **changes), status=422)
    assert client.send("GET", "state")["user"] is None


def test_auth_rate_limit_is_persistent_and_expires(tmp_path):
    clock = [time.time()]
    path = tmp_path / "rate.db"
    shop = Commerce(path, catalog(), clock=lambda: clock[0])
    client = Browser(shop)
    data = credentials()
    data.pop("name")
    for _ in range(10):
        client.send("POST", "login", data, status=401)
    other = Browser(Commerce(path, catalog(), clock=lambda: clock[0]))
    other.send("POST", "login", data, status=429)
    clock[0] += 601
    other.send("POST", "login", data, status=401)


@pytest.mark.parametrize("delivery,shipping,shipped", [
    ("regular", 20_000, "shipped"), ("pickup", 0, "ready"),
])
def test_checkout_and_customer_confirmation(buyer, delivery, shipping, shipped):
    products = buyer.send("GET", "products")
    buyer.select(2)
    buyer.select(1, "embun")
    data = buyer.checkout_data(delivery)
    order = buyer.send("POST", "orders", data)
    path = "orders/" + order["id"]
    expected_total = shipping + products[0]["price"] * 2 + products[1]["price"]
    assert order["shipping"] == shipping and order["total"] == expected_total
    assert order["delivery"] == delivery and order["address"] == data["address"]
    assert order["status"] == "processing" and order["phone"] == "+628100000123"
    assert len(order["items"]) == 2 and order["recipient"] == data["recipient"]
    assert set(order) == {"id", "created_at", "items", "delivery", "recipient", "phone", "address",
                          "shipping", "total", "status", "history"}
    assert all(set(line) == {"product_id", "name", "image", "price", "quantity"} for line in order["items"])
    assert datetime.fromisoformat(order["created_at"]).utcoffset().total_seconds() == 0
    assert buyer.send("GET", "state")["cart"] == []
    assert buyer.send("GET", "orders") == [order]
    assert buyer.send("POST", "orders", dict(data, items=data["items"][::-1])) == order
    buyer.send("POST", "orders", dict(data, recipient="Nama lain"), status=409)
    buyer.send("POST", path + "/receive", {}, status=409)
    assert advance(buyer.shop.path, order["id"])["status"] == shipped
    assert buyer.send("GET", path)["status"] == shipped
    buyer.send("POST", path + "/cancel", {}, status=409)
    final = buyer.send("POST", path + "/receive", {})
    assert final["status"] == "received"
    assert [e["status"] for e in final["history"]] == ["processing", shipped, "received"]
    assert all(set(e) == {"status", "at"} for e in final["history"])
    assert [e["at"] for e in final["history"]] == sorted(e["at"] for e in final["history"])
    buyer.send("POST", path + "/receive", {}, status=409)
    buyer.send("POST", path + "/cancel", {}, status=409)
    assert [x["stock"] for x in buyer.send("GET", "products")] == [10, 11]


def test_cancel_returns_stock_exactly_once_and_retains_order_history(buyer):
    order = buyer.buy(qty=4)
    assert buyer.shop.products()[0]["stock"] == 8
    path = "orders/" + order["id"]
    cancelled = buyer.send("POST", path + "/cancel", {})
    assert cancelled["status"] == "cancelled" and len(cancelled["history"]) == 2
    buyer.send("POST", path + "/cancel", {}, status=409)
    buyer.send("POST", path + "/receive", {}, status=409)
    with pytest.raises(ShopError, match="ORDER_ALREADY_ADVANCED"):
        advance(buyer.shop.path, order["id"])
    assert buyer.shop.products()[0]["stock"] == 12
    assert buyer.send("GET", path) == cancelled


def test_invalid_checkout_never_clears_cart_or_touches_stock(buyer):
    expected = buyer.select(2)["cart"]
    data = buyer.checkout_data()
    line = data["items"][0]
    invalid = [
        (422, {"request_id": "not-a-uuid"}), (422, {"items": [line, line]}),
        (422, {"recipient": " "}), (422, {"phone": "not a phone number"}),
        (422, {"address": "short"}), (422, {"items": []}), (422, {"total": 1}),
        (422, {"items": [dict(line, quantity=False)]}), (422, {"items": [dict(line, quantity=11)]}),
        (422, {"items": [dict(line, price=1.0)]}), (422, {"delivery": "unknown"}),
        (409, {"items": [dict(line, price=line["price"] + 1)]}),
        (409, {"items": [dict(line, product_id="embun")]}),
        (409, {"items": [dict(line, quantity=1)]}),
    ]
    for status, changed in invalid:
        buyer.send("POST", "orders", dict(data, **changed), status=status)
    assert buyer.send("GET", "state")["cart"] == expected
    assert buyer.send("GET", "orders") == []
    assert [product["stock"] for product in buyer.shop.products()] == [12, 12]
    assert buyer.send("POST", "orders", data)["status"] == "processing"


def test_auth_and_order_scope_are_independent_of_product_or_request_id(buyer):
    other = Browser(buyer.shop)
    other.register()
    buyer.select()
    data = buyer.checkout_data()
    order = buyer.send("POST", "orders", data)
    path = "orders/" + order["id"]
    assert other.send("GET", "orders") == []
    assert other.send("GET", path, status=404) == other.send("GET", "orders/missing", status=404)
    other.send("POST", path + "/cancel", {}, status=404)
    other.send("POST", path + "/receive", {}, status=404)
    other.select()
    new = other.send("POST", "orders", data)
    assert new["id"] != order["id"]
    assert other.send("GET", "orders") == [new]
    assert buyer.send("GET", "orders") == [order]
    with pytest.raises(ShopError, match="SCOPE_DENIED"):
        buyer.shop.observe(other.owner, order["id"])


def test_catalog_reload_preserves_claimed_stock_and_old_receipt_prices(buyer):
    original = buyer.buy(qty=3)
    buyer.select()
    old = buyer.checkout_data()
    changed = catalog(stock=1000)
    changed[0].update(price=changed[0]["price"] + 1000, name="Edisi baru")
    reopened = Commerce(buyer.shop.path, changed, secure=True)
    browser = Browser(reopened, bootstrap=False)
    browser.client.cookies.update(buyer.client.cookies)
    assert browser.send("GET", "state")["cart"] == [{"product_id": "aruna", "quantity": 1}]
    assert reopened.products()[0]["stock"] == 9
    assert browser.send("GET", "orders") == [original]
    browser.send("POST", "orders", old, status=409)
    assert browser.send("GET", "state")["cart"]
    next_order = browser.send("POST", "orders", browser.checkout_data())
    assert next_order["items"][0]["price"] == changed[0]["price"]
    assert browser.send("GET", "orders") == [next_order, original]
    with reopened.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_duplicate_checkout_racing_in_two_tabs_has_one_result(buyer):
    buyer.select(4)
    payload = buyer.checkout_data()
    barrier = Barrier(2, timeout=10)

    def submit(tab):
        barrier.wait()
        return tab.send("POST", "orders", payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(submit, [buyer, buyer.other_tab()])
    assert first == second
    assert buyer.send("GET", "orders") == [first]
    assert buyer.shop.products()[0]["stock"] == 8


def test_temporarily_unlisted_product_is_preserved_but_cannot_be_reserved(buyer):
    buyer.select(1)
    buyer.select(2, "embun")
    buyer.send("PUT", "favorites", {"product_id": "embun", "saved": True})
    draft = buyer.checkout_data()
    Commerce(buyer.shop.path, catalog()[:1])
    buyer.send("POST", "orders", draft, status=409)
    state = buyer.send("GET", "state")
    assert state["cart"] == [{"product_id": "aruna", "quantity": 1}] and state["favorites"] == []
    order = buyer.send("POST", "orders", buyer.checkout_data())
    assert [item["product_id"] for item in order["items"]] == ["aruna"]
    Commerce(buyer.shop.path, catalog())
    restored = buyer.send("GET", "state")
    assert restored["cart"] == [{"product_id": "embun", "quantity": 2}]
    assert restored["favorites"] == ["embun"]
    assert [item["stock"] for item in buyer.shop.products()] == [11, 12]


def test_last_unit_can_only_be_reserved_by_one_customer(tmp_path):
    store = Commerce(tmp_path / "store.db", catalog(stock=1))
    buyers = [Browser(store), Browser(store)]
    for client in buyers:
        client.register()
        client.select()
    barrier = Barrier(2, timeout=10)

    def checkout(client):
        payload = client.checkout_data()
        barrier.wait()
        return asyncio.run(client.client.post("/api/orders", json=payload, headers={"X-CSRF-Token": client.csrf}))

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(checkout, buyers))
    assert sorted(response.status_code for response in responses) == [200, 409]
    for client, result in zip(buyers, responses):
        assert len(client.send("GET", "orders")) == int(result.status_code == 200)
        assert len(client.send("GET", "state")["cart"]) == int(result.status_code == 409)
    assert store.products()[0]["stock"] == 0


def test_order_event_error_rolls_back_stock_receipt_and_cart(buyer):
    expected = buyer.select(3)["cart"]
    data = buyer.checkout_data()
    with buyer.shop.connect(write=True) as db:
        db.execute("""CREATE TRIGGER fail_history BEFORE INSERT ON order_events
                      BEGIN SELECT RAISE(ABORT, 'event unavailable'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        buyer.send("POST", "orders", data)
    assert buyer.shop.products()[0]["stock"] == 12
    assert buyer.send("GET", "orders") == []
    assert buyer.send("GET", "state")["cart"] == expected
    with buyer.shop.connect(write=True) as db:
        db.execute("DROP TRIGGER fail_history")
    assert buyer.send("POST", "orders", data)["status"] == "processing"


def test_fulfillment_cli_changes_one_order_and_rejects_qa_flags_for_normal_users(buyer):
    order = buyer.buy()
    other = buyer.buy("pickup")
    command = [sys.executable, "-m", "shop.commerce", "--db", str(buyer.shop.path), "advance", order["id"]]
    for extra, reason in [
        (["--delay-display"], "unrecognized arguments"),
        (["--qa", "--render-regression"], "unrecognized arguments"),
        (["--qa"], "QA_ACCOUNT_REQUIRED"),
    ]:
        attempt = subprocess.run(command + extra, cwd=ROOT, capture_output=True, text=True, timeout=30)
        assert attempt.returncode == 2 and reason in attempt.stderr
        assert buyer.send("GET", "orders/" + order["id"]) == order
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30, check=True)
    assert json.loads(result.stdout) == {"id": order["id"], "status": "shipped"}
    assert buyer.send("GET", "orders/" + other["id"]) == other
    with pytest.raises(ShopError, match="ORDER_ALREADY_ADVANCED"):
        advance(buyer.shop.path, order["id"])


@pytest.mark.parametrize("delivery,status", [("regular", "shipped"), ("pickup", "ready")])
def test_old_display_rows_do_not_control_any_order_read_or_write(shop, delivery, status):
    buyer = Browser(shop)
    buyer.register(qa=True)
    first, second, third = [buyer.buy(delivery) for _ in range(3)]
    for order in (first, second):
        advance(shop.path, order["id"], qa=True)
    with shop.connect(write=True) as db:
        db.execute("PRAGMA user_version=1")
        db.execute("""CREATE TABLE order_display (
            order_id TEXT PRIMARY KEY REFERENCES orders, revision INTEGER NOT NULL, render_revision INTEGER,
            FOREIGN KEY(order_id,revision) REFERENCES order_events(order_id,revision),
            FOREIGN KEY(order_id,render_revision) REFERENCES order_events(order_id,revision))""")
        db.executemany("INSERT INTO order_display VALUES(?,?,?)",
                       [(first["id"], 1, None), (second["id"], 2, 1), (third["id"], 1, None)])
        db.execute("CREATE TABLE display_refreshes (operation_id TEXT PRIMARY KEY)")
        db.execute("INSERT INTO display_refreshes VALUES('historical-audit')")
        db.execute("""CREATE TRIGGER never_refresh BEFORE UPDATE ON order_display
                      BEGIN SELECT RAISE(ABORT, 'historical table changed'); END""")

    reopened = Commerce(shop.path, catalog(), secure=True)
    tab = Browser(reopened, bootstrap=False)
    tab.client.cookies.update(buyer.client.cookies)
    tab.send("GET", "state")
    for order in (first, second):
        ref = order["id"]
        detail = tab.send("GET", "orders/" + ref)
        assert detail["status"] == status == detail["history"][-1]["status"]
        proof = reopened.observe(tab.owner, ref)
        assert proof["signal"] == "IN_SYNC" and proof["status"] == status and proof["revision"] == 2
        for secret in (tab.owner, buyer.data["email"], order["phone"], order["recipient"], order["address"]):
            if secret:
                assert secret not in json.dumps(proof)
        assert tab.send("POST", "orders/" + ref + "/receive", {})["status"] == "received"
    tab.send("POST", "orders/" + third["id"] + "/cancel", {})
    fourth = tab.buy(delivery)
    advance(shop.path, fourth["id"])
    assert [o["status"] for o in tab.send("GET", "orders")] == [status, "cancelled", "received", "received"]
    with reopened.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT count(*) FROM order_display").fetchone()[0] == 3
        assert db.execute("SELECT operation_id FROM display_refreshes").fetchone()[0] == "historical-audit"


@pytest.mark.parametrize("corrupt", [
    "DELETE FROM order_events WHERE order_id=?",
    "UPDATE orders SET revision=2 WHERE id=?",
    "UPDATE order_events SET status='cancelled' WHERE order_id=?",
    "INSERT INTO order_events VALUES(?,2,'shipped',2000000000)",
])
def test_inconsistent_ledger_prevents_reads_and_fulfillment(buyer, corrupt):
    buyer.select(2)
    payload = buyer.checkout_data()
    order = buyer.send("POST", "orders", payload)
    ref = order["id"]
    with buyer.shop.connect(write=True) as db:
        db.execute(corrupt, (ref,))
    assert buyer.shop.observe(buyer.owner, ref)["signal"] == "CONFLICT"
    buyer.send("GET", "orders", status=409)
    buyer.send("GET", "orders/" + ref, status=409)
    buyer.send("POST", "orders", payload, status=409)
    buyer.send("POST", "orders/" + ref + "/cancel", {}, status=409)
    buyer.send("POST", "orders/" + ref + "/receive", {}, status=409)
    with pytest.raises(ShopError, match="HISTORY_CONFLICT"):
        advance(buyer.shop.path, ref)
    other = Browser(buyer.shop)
    other.register()
    other.send("GET", "orders/" + ref, status=404)
    assert buyer.shop.products()[0]["stock"] == 10


def test_new_database_has_no_projection_or_refresh_and_replay_reads_current_revision(buyer):
    buyer.select()
    checkout = buyer.checkout_data()
    first = buyer.send("POST", "orders", checkout)
    for _ in range(3):
        order = buyer.buy()
        advance(buyer.shop.path, order["id"])
        assert buyer.send("GET", "orders/" + order["id"])["status"] == "shipped"
    advance(buyer.shop.path, first["id"])
    replay = buyer.send("POST", "orders", checkout)
    assert replay["status"] == "shipped" == replay["history"][-1]["status"]
    assert len(buyer.send("GET", "orders")) == 4
    with buyer.shop.connect() as db:
        assert db.execute("SELECT count(*) FROM order_events").fetchone()[0] == 8
        assert not db.execute("SELECT name FROM sqlite_master WHERE name IN ('order_display','display_refreshes')").fetchall()
    assert not hasattr(buyer.shop, "resync")


def test_failed_shipment_rolls_back_state_and_keeps_order_retryable(buyer):
    order = buyer.buy()
    ref = order["id"]
    with buyer.shop.connect(write=True) as db:
        db.execute("""CREATE TRIGGER fail_event BEFORE INSERT ON order_events
                      BEGIN SELECT RAISE(ABORT, 'event unavailable'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        advance(buyer.shop.path, ref)
    assert buyer.send("GET", "orders/" + ref) == order
    with buyer.shop.connect(write=True) as db:
        db.execute("DROP TRIGGER fail_event")
    advance(buyer.shop.path, ref)
    assert buyer.send("GET", "orders/" + ref)["status"] == "shipped"
