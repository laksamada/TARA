"""Capture Sela's technical intake using only a temporary local store and offline worker."""

import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from shop.commerce import connection
from shop.ops import review, stock
from scripts.storefront.storetest import base, browser

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / ".local" / "sela-technical-footage"
REPORTS = {
    "id": ("Kok nggak bisa tambah lagi?", "Pas dibuka di HP, gambarnya kepotong."),
    "en": ("I can't add more to my cart.", "The photo is cut off on my phone."),
}


def run(language, submit):
    output = CAPTURE / language
    output.mkdir(exist_ok=True, parents=True)
    limit, symptom = REPORTS[language]
    shots = {}
    with browser() as (_, page, path):
        assert page.url.startswith("http://127.0.0.1:")
        get = page.get_by_test_id

        def capture(name, *selectors):
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(350)
            assert not page.locator("input[type=password],.delivery-info").count()
            shots[name] = {css: [item.bounding_box() for item in page.locator(css).all()] for css in selectors}
            page.screenshot(path=output / (name + ".png"), caret="hide")

        def report(key, text, expected):
            get("help").click()
            expect(get("help-input")).to_be_visible()
            capture(key + "-intro", "dialog", ".chat-intro", ".composer")
            get("help-input").fill(text)
            capture(key + "-report", "dialog", ".composer", ".composer textarea", ".composer button")
            if submit:
                get("help-submit").click()
                expect(get("help-status")).to_have_text(expected)
                capture(key + "-reply", "dialog", ".message", ".chat-place")
            page.keyboard.press("Escape")

        stock(path, "aruna", 1)
        page.goto(base + "#produk/aruna")
        page.reload()
        get("add-to-cart").click()
        page.get_by_role("link", name="Lihat keranjang").last.click()
        more = page.get_by_role("button", name="Tambah Aruna")
        expect(more).to_be_disabled()
        capture("cart", ".cart-line", ".quantity", ".help-launcher")
        report("limit", limit, "Terjawab")
        expect(more).to_be_disabled()
        expect(page.locator(".quantity span")).to_have_text("1")

        page.goto(base + "#produk/aruna")
        expect(page.locator("main h1")).to_have_text("Aruna")
        report("unconfirmed", symptom, "Perlu pemeriksaan tim")
        if submit:
            pending, = review(path.parent / "conversations.db")
            assert pending["page"] == "product" and pending["reason"] == "NEEDS_REVIEW"
            get("help").click()
            get("help-history").click()
            expect(page.locator(".chat-history button")).to_have_count(2)
            capture("history", "dialog", ".chat-history")
            with connection(path.parent / "jira.db") as db:
                assert not db.execute("SELECT 1 FROM jira_outbox").fetchone()
        with connection(path) as db:
            assert not db.execute("SELECT 1 FROM orders").fetchone()
            assert db.execute("SELECT stock FROM products WHERE id='aruna'").fetchone()[0] == 1
    summary = {
        "source": "local temporary storefront", "model": "offline", "submitted": submit,
        "evidence": {"limit": "verified stock limit", "unconfirmed": "synthetic report only"},
        "frames": shots,
    }
    (output / "shots.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(language, len(shots), "local frames", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--submit", action="store_true", help="Submit to the temporary local worker")
    parser.add_argument("--lang", choices=("en", "id", "both"), default="both")
    args = parser.parse_args()
    if (ROOT / ".local/browsers").is_dir():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".local/browsers"))
    for lang in REPORTS if args.lang == "both" else [args.lang]:
        run(lang, args.submit)
