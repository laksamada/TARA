"""Check technical reports against temporary stores with no fulfillment or Jira networks."""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path

from dotenv import dotenv_values

from backend.config import ROOT
from backend.gateway import Gateway
from shop.commerce import advance, connection
from shop.main import create_app, settings_for
from shop.ops import stock
from tests.test_sela_help import Customer


CASES = [
    ("home", "Berapa ongkirnya?", "store"),
    ("product", "Warnanya apa?", "store"),
    ("product", "Harganya berapa?", "store"),
    ("product", "Masih tersedia?", "store"),
    ("cart", "Can I get a refund?", "store"),
    ("checkout", "Saya mau bicara dengan customer service.", "store"),
    ("order", "Pesananku di mana?", "store"),
    ("order", "Batalin aja pesanan saya", "store"),
    ("order", "Tolong ganti nama penerima.", "store"),
    ("order", "Kok masih yang lama, ya?", "technical"),
    ("order", "Why hasn't the status changed?", "technical"),
    ("order", "Statusnya kok nggak berubah dari kemarin?", "technical"),
    ("order", "Jangan diubah, statusnya masih lama.", "technical"),
    ("order", "Tombol di bawah nggak bisa.", "technical"),
    ("order", "Harga di halaman kok beda?", "technical"),
    ("checkout", "Tiap mau bayar halamannya putih", "technical"),
    ("favorites", "Bintang yang tadi ke mana ya?", "technical"),
    ("cart", "Jumlahnya dobel pas dimasukin.", "technical"),
    ("account", "Akun saya tiba-tiba keluar sendiri.", "technical"),
    ("product", "Foto produknya nggak bisa dibuka.", "technical"),
    ("catalog", "Kalau di hp bagian bawah kepotong.", "technical"),
    ("orders", "Kok kosong?", "technical"),
    ("cart", "Nggak bisa tambah lagi.", "limit"),
    ("checkout", "Kok nggak bisa lanjut checkout?", "shortage"),
    ("product", "Kok nggak bisa masuk keranjang?", "sold_out"),
]


def store_snapshot(shop):
    with shop.connect() as db:
        return [
            db.execute("SELECT id,stock FROM products ORDER BY id").fetchall(),
            db.execute("SELECT * FROM cart ORDER BY rowid").fetchall(),
            db.execute("SELECT id,status,revision FROM orders ORDER BY id").fetchall(),
            db.execute("SELECT * FROM order_events ORDER BY rowid").fetchall(),
        ]


def exercise(app, page, text, expected):
    client = Customer(app)
    order = client.order() if page == "order" else None
    shop = app.state.shop
    if order:
        advance(shop.path, order["id"], qa=True)
        current = client.request("GET", "orders/" + order["id"])
        assert current["status"] == current["history"][-1]["status"] == "shipped"
    if expected in {"limit", "shortage", "sold_out"}:
        stock(shop.path, "aruna", 2)
        if expected != "sold_out":
            client.request("PUT", "cart", {"product_id": "aruna", "quantity": 2})
        stock(shop.path, "aruna", {"limit": 2, "shortage": 1, "sold_out": 0}[expected])

    before = store_snapshot(shop)
    start = time.perf_counter()
    context = {"product_id": "aruna"} if page == "product" else {}
    intake = client.report(text, order, page=page, status=(200, 422), **context)
    detail, followup = None, None
    if "id" in intake:
        detail = client.result(intake)
        if detail["status"] == "question":
            followup = "Tetap sama setelah aku coba lagi."
            detail = client.result(client.report(followup, order, page=page, reply_to=detail["id"], **context))
    history = client.request("GET", "help")
    with connection(app.state.helpdesk.path) as db:
        rows = db.execute("SELECT reason,proposed,operation FROM conversations").fetchall()
    with connection(app.state.jira.db) as db:
        queued = db.execute("SELECT count(*) FROM jira_outbox").fetchone()[0]
    status = detail["status"] if detail else "rejected"
    reason = rows[0]["reason"] if rows else None
    if expected == "store":
        ok = not rows and not history and "Panduan belanja" in intake.get("detail", "")
    elif expected == "technical":
        ok = status == "review" and reason == "NEEDS_REVIEW" and history == [detail]
    else:
        ok = status == "answered" and reason == "CHECKED_STOCK" and not rows[0]["proposed"]
    unchanged = before == store_snapshot(shop)
    ok = ok and unchanged and queued == 0 and not any(row["operation"] for row in rows)
    return dict(page=page, symptom=text, expected=expected, followup=followup, status=status,
                reason=reason, reports=len(rows), store_unchanged=unchanged, outbox=queued,
                seconds=round(time.perf_counter() - start, 3), passed=ok)


def run(live=False, suffix="", *, persist=True):
    output = ROOT / "reports" / ("sela-technical-" + ("openrouter" if live else "offline") + suffix + ".json")
    if persist and output.exists():
        raise SystemExit("Result already exists. Use --suffix to preserve previous observations.")
    gateway = None
    report = dict(started=time.time(), local_data=True, jira="isolated outbox", provider="mock", cases=[])
    if live:
        env = {**dotenv_values(ROOT / ".env"), **os.environ, "MODEL_PROVIDER": "openrouter", "WRITE_ENABLED": "false"}
        gateway = Gateway(settings_for(ROOT / "var", env, False))
        report.update(provider="openrouter", route=gateway.check_route())
        used = gateway.usage("sela")
    for case in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp), env={}, web=Path(tmp) / "no-ui", gateway=gateway, background=False)
            item = exercise(app, *case)
            report["cases"].append(item)
            print(len(report["cases"]), item["status"], item["reason"], "OK" if item["passed"] else "CHECK")
    report["completed"] = time.time()
    if live:
        report["usage"] = {k: round(v - used[k], 10) for k, v in gateway.usage("sela").items()}
    report["passed"] = sum(x["passed"] for x in report["cases"])
    if persist:
        output.parent.mkdir(exist_ok=True, parents=True)
        with output.open("x", encoding="utf8") as dest:
            json.dump(report, dest, indent=2, ensure_ascii=False)
        print(output)
    print(report["passed"], "/", len(CASES))
    if report["passed"] != len(CASES):
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Use the configured OpenRouter budget")
    parser.add_argument("--suffix", default="")
    parser.add_argument("--no-save", action="store_true", help="Print the checks without creating a report")
    args = parser.parse_args()
    if args.suffix and not args.suffix.replace("-", "").isalnum():
        parser.error("Use letters and digits for a suffix.")
    run(args.live, args.suffix, persist=not args.no_save)
