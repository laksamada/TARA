"""Run from the repo root after `npm run build` in widget/. Uses temporary data and an installed Chrome or Edge.

Host pages live on localhost and Tara on 127.0.0.1, so every frame here is cross-origin.
"""
import base64
import hashlib
import hmac
import json
import re
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tara.core import flow
from tara.core.context import Context
from tara.core.db import Database
from tara.core.settings import Settings
from tara.core.text import clean_path
from tara.core.web import digest
from tara.intake import api, sample

HERE = ROOT / "widget"
SHOTS = ROOT / ".local" / "widget-shots"
AXE = (HERE / "node_modules/axe-core/axe.min.js").read_text(encoding="utf8")
IDENTITY = "i" * 40
LABEL = "Laporkan masalah"


class Tara:
    def __init__(self, folder):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.origin = f"http://127.0.0.1:{self.port}"
        settings = Settings(data=Path(folder), intake_origin=self.origin, secret="k" * 40)
        self.db = Database(settings.database)
        self.app = FastAPI()
        self.app.include_router(api.build(Context(settings, self.db)))
        with self.db.write() as db:
            db.execute("INSERT INTO orgs VALUES('o','Org',1)")
            db.execute("INSERT INTO users VALUES('u','rina@kantor.example','Rina',x'00',x'00',1)")

    def project(self, key, *origins, secret=None, sample=0):
        with self.db.write() as db:
            db.execute("""INSERT INTO projects(id,org_id,name,site_key,contact_id,identity_secret,sample,created)
                          VALUES(?,'o','Toko Melati',?,'u',?,?,1)""", (key, "pk_" + key, secret, sample))
            db.executemany("INSERT INTO origins VALUES(?,?,?)", [(key, o, n) for n, o in enumerate(origins)])

    def start(self):
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="critical"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(.02)

    def stop(self):
        self.server.should_exit = True
        self.server.force_exit = True
        self.thread.join(8)

    def one(self, sql, *values):
        with self.db.read() as db:
            row = db.execute(sql, values).fetchone()
            return dict(row) if row else None

    def last(self):
        row = self.one("SELECT * FROM tickets ORDER BY rowid DESC LIMIT 1")
        found = self.one("SELECT data FROM signals WHERE ticket_id=?", row["id"])
        return row, json.loads(found["data"]) if found else None


@contextmanager
def site(pages, headers=None):
    """A small website on its own port. Paths under /api/ fail with the number in their name."""
    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path.split("?")[0]
            status, kind, body = 200, "text/html; charset=utf-8", pages.get(path)
            if path.startswith("/api/"):
                status, kind, body = int(path.split("/")[2][1:]), "application/json", "{}"
            elif body is None:
                status, body = (200, pages["/"]) if "." not in path else (404, "")
            if path.endswith(".js"):
                kind = "text/javascript"
            if path.endswith(".css"):
                kind = "text/css"
            data = body.encode()
            self.send_response(status)
            for name, value in {"Content-Type": kind, "Content-Length": str(len(data)), **(headers or {})}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)
        do_GET = do_POST = do_PUT = do_DELETE = answer

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *_: None  # Requests that a check aborts on purpose.
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://localhost:{server.server_port}"
    finally:
        server.shutdown()


def html(body, head=""):
    return f"""<!doctype html><html lang="id"><head><meta charset="utf-8"><link rel="icon" href="data:,">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Bayar pesanan</title>{head}</head>
<body><main><h1>Bayar pesanan</h1>{body}</main></body></html>"""


def tag(tara, key, extra=""):
    # Without crossorigin the browser hides unhandled fetch failures whose stack passes through another site's script.
    return f'<script async crossorigin src="{tara.origin}/widget/v1.js" data-site="pk_{key}" {extra}></script>'


FORM = '<form><label>Alamat kirim <input id="address"></label> <button type="button" id="pay">Bayar</button></form>'


def jwt(key, sub, name=None):
    now = int(time.time())
    part = lambda value: base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
    text = part({"alg": "HS256"}) + "." + part({"aud": key, "sub": sub, "iat": now, "exp": now + 300, "name": name})
    return text + "." + base64.urlsafe_b64encode(hmac.new(IDENTITY.encode(), text.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()


class Visit:
    """One browser context that fails on any console error the check did not expect."""
    def __init__(self, browser, expected=(), **options):
        self.context = browser.new_context(**{"viewport": {"width": 1280, "height": 800}, "locale": "id-ID", **options})
        self.page = self.context.new_page()
        self.expected, self.noise = expected, []
        self.page.on("console", lambda m: self.noise.append(m.text) if m.type in ("error", "warning") else None)
        self.page.on("pageerror", lambda e: self.noise.append(str(e)))

    def open(self, url):
        self.page.goto(url)
        try:
            self.page.wait_for_function("!!(window.Tara && window.Tara.open)", timeout=8000)
        except Exception:
            raise AssertionError(["The loader did not start", self.noise]) from None
        return self.page

    @property
    def button(self):
        return self.page.locator("tara-widget button.open")

    @property
    def panel(self):
        return self.page.get_by_role("dialog", name=LABEL)

    @property
    def frame(self):
        return self.page.frame_locator("tara-widget iframe")

    def raw_frame(self):
        return next(f for f in self.page.frames if "/frame/" in f.url)

    def shot(self, name):
        self.page.wait_for_timeout(150)
        self.page.screenshot(path=SHOTS / f"{name}.png")

    def close(self):
        rest = [line for line in self.noise if not any(re.search(p, line) for p in self.expected)]
        assert not rest, rest
        self.context.close()


def audit(frame, name):
    frame.evaluate(AXE)
    issues = frame.evaluate("""async () => (await axe.run(document, {runOnly:{type:'tag',
        values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations
        .map(v => [v.id, v.nodes.map(n => n.target + ' ' + n.failureSummary)])""")
    assert not issues, (name, issues)


def wide(frame):
    over = frame.evaluate("""() => document.documentElement.scrollWidth <= innerWidth ? [] : [innerWidth, document.documentElement.scrollWidth,
        ...[...document.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > innerWidth).map(e => e.outerHTML.slice(0, 90))]""")
    assert not over, ("The page scrolls sideways", over)


def check_plain(browser, tara):
    """The whole path on an ordinary page: failures recorded, form kept, report sent, answered and confirmed."""
    with site({"/": html(FORM + tag(tara, "plain"))}) as origin:
        tara.project("plain", origin)
        visit = Visit(browser, expected=[r"status of (500|422|503)", "Failed to load resource", "rusak", "Failed to fetch"])
        requests = []
        visit.page.on("request", lambda r: requests.append((r.url, r.frame == visit.page.main_frame)))
        page = visit.open(origin + "/bayar/88123?kode=abc#x")
        page.fill("#address", "Jalan Melati")
        expect(visit.button).to_be_visible()
        assert page.locator("tara-widget iframe").count() == 0, "The frame must not load before it is needed"

        # Originals keep their meaning: status, body, thrown value, rejection and unhandled rejection.
        seen = page.evaluate("""async () => {
            const out = {};
            addEventListener('unhandledrejection', e => { out.unhandled = (out.unhandled || 0) + 1; });
            const r = await fetch('/api/s500/orders/99812?token=abc', {method: 'post', body: '{}'});
            out.status = r.status; out.body = await r.text(); out.native = r instanceof Response;
            out.rejected = await fetch('http://localhost:1/pay').catch(e => e instanceof TypeError);
            const stop = new AbortController(); stop.abort('sudah');
            out.aborted = await fetch('/ok', {signal: stop.signal}).catch(e => e);
            const gone = new AbortController(); const late = fetch('/ok', {signal: gone.signal}); gone.abort();
            out.abortName = await late.catch(e => e.name);
            out.opaque = (await fetch('/ok', {mode: 'no-cors'})).ok;
            out.invalid = await fetch('http://').catch(e => e.name);
            out.request = (await fetch(new Request('/api/s503/stock', {method: 'PUT'}))).status;
            out.xhr = await new Promise(done => { const x = new XMLHttpRequest(); x.open('DELETE', '/api/s422/cart');
                x.onloadend = () => done([x.status, x.responseText]); x.send(); });
            fetch('http://localhost:1/lost');
            setTimeout(() => { throw new TypeError('rusak https://toko.example/users/budi@contoh.id?x=1'); });
            await new Promise(r => setTimeout(r, 2600));
            return out; }""")
        assert seen == {"unhandled": 1, "status": 500, "body": "{}", "native": True, "rejected": True, "aborted": "sudah",
                        "abortName": "AbortError", "opaque": True, "invalid": "TypeError", "request": 503, "xhr": [422, "{}"]}, seen
        assert not [u for u, _ in requests if u.startswith(tara.origin) and "/widget/v1.js" not in u], "The loader made a request"

        visit.button.focus()
        page.keyboard.press("Enter")
        field = visit.frame.get_by_label("Apa yang terjadi?")
        expect(field).to_be_focused()
        expect(visit.panel).to_be_visible()
        assert page.input_value("#address") == "Jalan Melati"
        visit.shot("form-light")
        audit(visit.raw_frame(), "form")
        audit(page, "host with panel")
        assert all(main is False or "/api/" in u or u.startswith(origin) or "localhost:1/" in u or u.endswith("/widget/v1.js")
                   for u, main in requests), "Only the frame may talk to Tara"

        visit.frame.get_by_text("Yang ikut dikirim").click()
        details = visit.frame.locator("form dl")
        for text in ("/bayar/:id", "Bayar pesanan", "POST /api/s500/orders/:id", "PUT /api/s503/stock", "DELETE /api/s422/cart",
                     "tidak ada jawaban", "TypeError: rusak /users/:id"):
            expect(details).to_contain_text(text)
        for text in ("abc", "budi", "88123", "99812", "Jalan Melati", "/ok"):
            expect(details).not_to_contain_text(text)
        visit.shot("form-attached")
        audit(visit.raw_frame(), "attached")

        # Escape closes and returns focus. The half-written report and the page's form stay.
        field.fill("Tombol bayar tidak jalan, email saya budi@contoh.id")
        page.keyboard.press("Escape")
        expect(visit.panel).to_be_hidden()
        expect(visit.button).to_be_focused()
        page.keyboard.press("Enter")
        expect(field).to_have_value("Tombol bayar tidak jalan, email saya budi@contoh.id")
        page.locator("tara-widget header button").focus()
        page.keyboard.press("Escape")
        expect(visit.panel).to_be_hidden()
        page.evaluate("document.querySelector('tara-widget').shadowRoot.querySelector('dialog').close(); Tara.open()")
        page.wait_for_timeout(100)
        expect(visit.button).to_be_hidden()

        # A lost connection keeps the text, and the retry is the same report.
        page.route("**/intake/*/reports", lambda route: (route.fetch(), route.abort())[-1])
        send = visit.frame.get_by_role("button", name="Kirim laporan")
        send.click()
        expect(visit.frame.get_by_role("alert")).to_contain_text("koneksi terputus")
        expect(field).to_have_value("Tombol bayar tidak jalan, email saya budi@contoh.id")
        visit.shot("form-error")
        first = tara.last()[0]["id"]
        page.unroute("**/intake/*/reports")
        send.click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_focused()
        row, signals = tara.last()
        assert row["id"] == first and tara.one("SELECT count(*) AS n FROM tickets WHERE project_id='plain'")["n"] == 1
        assert signals["page"] == "/bayar/:id" and signals["viewport"] == "1280x800" and "Windows" in signals["browser"]
        assert {(r["method"], r["path"], r["status"]) for r in signals["requests"]} == {
            ("POST", "/api/s500/orders/:id", 500), ("GET", "/pay", 0), ("PUT", "/api/s503/stock", 503),
            ("DELETE", "/api/s422/cart", 422), ("GET", "/lost", 0)}, signals["requests"]
        for text in (row["id"], "Untuk Toko Melati, dikirim", "Kamu boleh menutup halaman ini.", "di peramban yang sama", "Kami menyamarkan alamat email", "[email disamarkan]"):
            expect(visit.frame.locator("main")).to_contain_text(text)
        visit.shot("receipt-new")
        audit(visit.raw_frame(), "receipt")

        # Follow-up question, staff reply, release and confirmation arrive without a reload.
        with tara.db.write() as db:
            db.execute("UPDATE tickets SET question='what_happened' WHERE id=?", (row["id"],))
            flow.set_ticket(db, time.time(), row["id"], "question")
        answer = visit.frame.get_by_role("button", name="Muncul pesan error")
        expect(answer).to_be_visible(timeout=9000)
        visit.shot("receipt-question")
        audit(visit.raw_frame(), "question")
        answer.click()
        expect(answer).to_have_count(0)
        assert tara.last()[0]["question_answer"] == "Muncul pesan error"
        reply = visit.frame.get_by_label("Ada yang mau ditambahkan?")
        reply.fill("Belum dikirim")
        with tara.db.write() as db:
            ticket = db.execute("SELECT * FROM tickets WHERE id=?", (row["id"],)).fetchone()
            flow.event(db, time.time(), "o", "reply", "Sedang kami cek <b>ya</b>", ticket=row["id"], actor="Rina", author="team", public=True)
            flow.to_problem(db, time.time(), ticket, title="Bayar gagal")
            flow.release(db, time.time(), db.execute("SELECT * FROM problems").fetchone(), "Dewi")
        expect(visit.frame.get_by_role("heading", name="Sudah bisa?")).to_be_visible(timeout=20000)
        expect(visit.frame.locator("main")).to_contain_text("Sedang kami cek <b>ya</b>")
        expect(reply).to_have_value("Belum dikirim")
        visit.shot("receipt-released")
        audit(visit.raw_frame(), "released")
        visit.frame.get_by_role("button", name="Masih bermasalah").click()
        visit.frame.get_by_label("Apa yang masih salah?").fill("Tetap sama")
        visit.frame.get_by_role("button", name="Kirim", exact=True).click()
        expect(visit.frame.locator(".status")).to_contain_text("Perlu perbaikan")
        # News that changes no status text is said in words, once.
        news = visit.frame.locator("[role=status].unseen")
        reply.fill("Di Safari juga")
        visit.frame.get_by_role("button", name="Kirim keterangan").click()
        expect(news).to_have_text("Keteranganmu terkirim.")
        with tara.db.write() as db:
            flow.event(db, time.time(), "o", "reply", "Terima kasih, kami cek lagi", ticket=row["id"], actor="Rina", author="team", public=True)
        expect(news).to_have_text("Ada balasan baru dari petugas.", timeout=20000)
        with tara.db.write() as db:
            flow.release(db, time.time(), db.execute("SELECT * FROM problems").fetchone(), "Dewi")
        visit.frame.get_by_role("button", name="Ya, sudah").click(timeout=20000)
        expect(visit.frame.locator(".status")).to_contain_text("Selesai")
        assert tara.one("SELECT status FROM problems")["status"] == "verified"
        visit.frame.get_by_role("button", name="Salin tautan laporan").click()
        expect(visit.frame.locator(".foot + .hint")).to_contain_text("bisa membuka laporanmu")

        # The next report starts clean and the earlier one is listed.
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        expect(field).to_have_value("")
        expect(visit.frame.get_by_role("heading", name="Laporanmu sebelumnya")).to_be_visible()
        visit.shot("form-recent")
        visit.frame.get_by_text("Yang ikut dikirim").click()
        expect(details).to_contain_text("/bayar/:id")
        expect(details).not_to_contain_text("rusak")
        audit(visit.raw_frame(), "recent")
        visit.frame.get_by_text("Tombol bayar tidak jalan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu", exact=True)).to_be_visible()
        visit.frame.get_by_role("button", name="Kembali ke formulir").click()
        visit.frame.get_by_label("Sertakan rincian teknis").uncheck()
        field.fill("Hal lain")
        page.keyboard.press("Control+Enter")
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        assert tara.last()[1] is None

        # Switched off, the page has its own functions back.
        gone = page.evaluate("""() => { const f = fetch, o = XMLHttpRequest.prototype.open; Tara.remove();
            return [f !== fetch, o !== XMLHttpRequest.prototype.open, /native/.test(fetch), !!document.querySelector('tara-widget'), typeof Tara]; }""")
        assert gone == [True, True, True, False, "undefined"], gone
        assert page.input_value("#address") == "Jalan Melati"
        visit.close()


def check_single_page_app(browser, tara):
    app = """
      history.replaceState(null, '', '/mulai');
      window.go = path => { history.pushState(null, '', path); document.title = path; };
      window.swap = () => { document.body.innerHTML = '<main><h1>Baru</h1></main>'; };"""
    body = f'{FORM}<script src="/app.js"></script>{tag(tara, "spa")}{tag(tara, "spa")}<div id="Tara"></div>'
    with site({"/": html(body), "/app.js": app}) as origin:
        tara.project("spa", origin, secret=IDENTITY)
        with tara.db.write() as db:
            db.execute("INSERT INTO installs(project_id,check_digest,check_expires) VALUES('spa',?,?)", (digest("kode-uji-1"), time.time() + 900))
        visit = Visit(browser)
        page = visit.open(origin + "/?tara_check=kode-uji-1")
        # The app rewrote the address before the loader ran. The check still opens by itself.
        assert page.url == origin + "/mulai"
        send = visit.frame.get_by_role("button", name="Kirim laporan uji")
        expect(send).to_be_visible()
        assert page.locator("tara-widget").count() == 1
        visit.shot("check-mode")
        send.click()
        expect(visit.frame.locator(".status")).to_contain_text("Laporan uji")
        assert tara.last()[0]["test"] == 1 and tara.one("SELECT count(*) AS n FROM jobs WHERE project_id='spa'")["n"] == 0
        install = tara.one("SELECT * FROM installs WHERE project_id='spa'")
        assert install["checked_at"] and install["script_at"] and install["report_at"]
        page.keyboard.press("Escape")

        token = jwt("pk_spa", "77", "Budi S")
        page.evaluate("([t]) => { Tara.identify(async () => t); Tara.setContext({release: '2026.12.1'}); go('/akun/pesanan/44556677'); swap(); }", [token])
        visit.button.click()
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_hidden()
        field = visit.frame.get_by_label("Apa yang terjadi?")
        field.fill("Pesanan saya hilang")
        page.wait_for_timeout(200)  # The list of earlier reports still changes the height of the panel.
        visit.frame.get_by_role("button", name="Kirim laporan", exact=True).click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        row, signals = tara.last()
        assert (row["reporter_sub"], row["reporter_name"], row["test"]) == ("77", "Budi S", 0)
        assert (signals["page"], signals["release"]) == ("/akun/pesanan/:id", "2026.12.1")
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        expect(visit.frame.get_by_text("Pesanan saya hilang")).to_be_visible()
        # Signing out hides that person's reports, also on this browser.
        page.evaluate("Tara.logout()")
        expect(visit.frame.get_by_text("Pesanan saya hilang")).to_have_count(0)
        expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_visible()
        # An application may throw while making a token. The report is still sent, as unverified.
        page.evaluate("Tara.identify(() => { throw new Error('x'); })")
        field.fill("Tanpa identitas")
        visit.frame.get_by_role("button", name="Kirim laporan", exact=True).click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        assert tara.last()[0]["reporter_sub"] is None
        # Removing everything, including the button, is repaired by the next open().
        page.evaluate("document.querySelector('tara-widget').remove(); Tara.open()")
        expect(visit.panel).to_be_visible()
        visit.close()


def check_shared_computer(browser, tara):
    """Two people use one browser. The second must not see or continue what the first wrote."""
    with site({"/": html(FORM + tag(tara, "shared"))}) as origin:
        tara.project("shared", origin, secret=IDENTITY)
        visit = Visit(browser)
        page = visit.open(origin)
        ani, budi = jwt("pk_shared", "ani", "Ani"), jwt("pk_shared", "budi", "Budi")
        sign_in = "t => Tara.identify(async () => t)"
        page.evaluate(sign_in, ani)
        visit.button.click()
        field, contact = visit.frame.get_by_label("Apa yang terjadi?"), visit.frame.get_by_label("Kontak (boleh kosong)")
        expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_hidden()
        field.fill("Gaji saya bulan ini salah")
        contact.fill("ani@kantor.example")
        page.wait_for_timeout(200)  # The panel still grows to its full height. A click in that moment can miss.
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        page.keyboard.press("Escape")
        expect(visit.button).to_be_focused()
        page.focus("#address")
        page.evaluate("Tara.logout()")
        page.evaluate(sign_in, budi)
        page.wait_for_timeout(500)
        assert page.evaluate("document.activeElement.id") == "address", "The closed panel took the cursor"
        visit.button.click()
        expect(field).to_be_focused()
        expect(visit.frame.locator("main")).not_to_contain_text("Gaji saya")
        expect(contact).to_have_value("")
        visit.shot("next-person")

        # A failed answer from the page is not a sign-out. A real change also clears words that were never sent.
        field.fill("Tulisan Budi")
        page.evaluate("Tara.identify(() => { throw new Error('x'); })")
        page.wait_for_timeout(300)
        expect(field).to_have_value("Tulisan Budi")
        page.evaluate("Tara.logout()")
        expect(field).to_have_value("")
        # Words written before signing in belong to the person who signs in.
        field.fill("Belum masuk")
        page.evaluate(sign_in, ani)
        expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_hidden()
        expect(field).to_have_value("Belum masuk")
        # The same holds on a site that loads a new page to sign someone out.
        page.reload()
        page.wait_for_function("!!window.Tara")
        page.evaluate(sign_in, budi)
        visit.button.click()
        expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_hidden()
        expect(field).to_have_value("")
        visit.close()

    def send(visit, words):
        visit.frame.get_by_label("Apa yang terjadi?").fill(words)
        visit.page.wait_for_timeout(200)
        visit.frame.get_by_role("button", name="Kirim laporan").click()

    earlier = "Laporanmu sebelumnya"
    failing = "Tara.identify(() => { throw new Error('x'); })"
    received = lambda visit: expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
    kept = "() => JSON.parse(localStorage['tara:receipts'] ?? '[]').map(r => r.sub ?? null)"
    with site({"/": html(FORM + tag(tara, "shared"))}) as origin:
        with tara.db.write() as db:
            db.execute("INSERT INTO origins VALUES('shared',?,1)", (origin,))
        # The account changes while a report is on its way, by a sign-in or only a sign-out.
        for change in ("t => { Tara.logout(); Tara.identify(async () => t); }", "() => Tara.logout()"):
            visit = Visit(browser)
            page = visit.open(origin)
            page.evaluate(sign_in, ani)
            visit.button.click()
            expect(visit.frame.get_by_label("Nama (boleh kosong)")).to_be_hidden()
            held = []
            page.route("**/intake/*/reports", lambda route: held.append(route))
            send(visit, "Gaji saya bulan ini salah")
            while not held:
                page.wait_for_timeout(50)
            page.evaluate(change, budi)
            field = visit.frame.get_by_label("Apa yang terjadi?")
            expect(field).to_have_value("")
            field.fill("Tulisan berikutnya")
            with page.expect_response("**/intake/*/reports"):
                held[0].continue_()
            page.wait_for_timeout(500)
            expect(field).to_have_value("Tulisan berikutnya")
            expect(visit.frame.locator("main")).not_to_contain_text("Gaji saya")
            assert visit.raw_frame().evaluate(kept) == ["ani"], "The receipt has the wrong owner"
            visit.close()

        # The page cannot say who is signed in at the moment of sending. The receipt still belongs to Ani.
        visit = Visit(browser)
        page = visit.open(origin)
        page.evaluate(sign_in, ani)
        visit.button.click()
        name, contact = visit.frame.get_by_label("Nama (boleh kosong)"), visit.frame.get_by_label("Kontak (boleh kosong)")
        expect(name).to_be_hidden()
        page.evaluate(failing)
        contact.fill("ani@kantor.example")
        send(visit, "Gaji Ani")
        received(visit)
        assert visit.raw_frame().evaluate(kept) == ["ani"]
        # A new page whose callback fails says nothing about who is here now.
        page.reload()
        page.wait_for_function("!!window.Tara")
        page.evaluate(failing)
        visit.button.click()
        expect(name).to_be_visible()
        page.wait_for_timeout(500)
        expect(visit.frame.get_by_text(earlier)).to_be_hidden()
        expect(contact).to_have_value("")
        name.fill("Cici")
        send(visit, "Tidak bisa masuk")
        received(visit)
        assert tara.last()[0]["reporter_name"] == "Cici"
        # Words that Ani left unsent stay hers, also when the next page cannot name her.
        page.evaluate(sign_in, ani)
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        expect(name).to_be_hidden()
        visit.frame.get_by_label("Apa yang terjadi?").fill("Lembur saya hilang")
        page.reload()
        page.wait_for_function("!!window.Tara")
        page.evaluate(failing)
        visit.button.click()
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_have_value("Lembur saya hilang")
        page.wait_for_timeout(200)
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        received(visit)
        assert visit.raw_frame().evaluate(kept) == ["ani", None, "ani"]
        page.evaluate(sign_in, budi)
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_be_visible()
        expect(visit.frame.get_by_text(earlier)).to_be_visible()
        expect(visit.frame.locator("main")).not_to_contain_text("Lembur saya")
        visit.close()


def check_open_panel(browser, tara):
    """The person repeats the failing step while the panel is open."""
    with site({"/": html(FORM + tag(tara, "live"))}) as origin:
        tara.project("live", origin)
        visit = Visit(browser, expected=["status of 500", "rusak"])
        page = visit.open(origin + "/keranjang")
        visit.button.click()
        field = visit.frame.get_by_label("Apa yang terjadi?")
        expect(field).to_be_focused()
        field.fill("Bayar gagal")
        page.click("#address")
        fail = """async () => { await fetch('/api/s500/bayar', {method: 'POST'}); setTimeout(() => { throw new TypeError('rusak'); }); }"""
        page.evaluate("history.pushState(null, '', '/bayar')")
        page.evaluate(fail)
        visit.frame.get_by_text("Yang ikut dikirim").evaluate("e => { e.parentElement.open = true; }")
        expect(visit.frame.locator("form dl")).to_contain_text("POST /api/s500/bayar")
        expect(visit.frame.locator("form dl")).to_contain_text("rusak")
        assert page.evaluate("document.activeElement.id") == "address", "A failure moved the cursor into the panel"
        page.evaluate("history.pushState(null, '', '/selesai')")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        signals = tara.last()[1]
        assert signals["page"] == "/selesai" and [r["path"] for r in signals["requests"]] == ["/api/s500/bayar"], signals
        assert [e["message"] for e in signals["errors"]] == ["TypeError: rusak"], signals
        # What fails after that belongs to the next report, and only that.
        page.evaluate("fetch('/api/s500/lain')")
        page.wait_for_timeout(700)
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        field.fill("Ada lagi")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        signals = tara.last()[1]
        assert [r["path"] for r in signals["requests"]] == ["/api/s500/lain"] and not signals["errors"], signals
        # The page needs two seconds to name the person. A failure in that time belongs to this report only.
        page.evaluate("Tara.identify(() => new Promise(done => setTimeout(done, 2000, null)))")
        page.wait_for_timeout(2300)
        found = []
        for text in ("Masih gagal", "Hal lain"):
            visit.frame.get_by_role("button", name="Tulis laporan lain").click()
            page.wait_for_timeout(300)
            field.fill(text)
            visit.frame.get_by_role("button", name="Kirim laporan").click()
            page.wait_for_timeout(400)
            if not found:
                page.evaluate("fetch('/api/s500/telat')")
            expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible(timeout=9000)
            found.append([r["path"] for r in tara.last()[1]["requests"]])
        assert found == [["/api/s500/telat"], []], found
        visit.close()
        # On a low window, the click that comes back from the page must still press the button.
        for height in (650, 420):
            visit = Visit(browser, viewport={"width": 1280, "height": height})
            page = visit.open(origin)
            visit.button.click()
            visit.frame.get_by_label("Apa yang terjadi?").fill("Bayar gagal")
            visit.frame.locator("#help").click()
            page.click("#address")
            button = visit.frame.get_by_role("button", name="Kirim laporan")
            button.scroll_into_view_if_needed()
            page.wait_for_timeout(200)
            box = button.bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, delay=80)
            expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
            visit.close()


def evaluate_ts(source, expression, *, folder=HERE):
    """Bundle one TypeScript file and return a JSON value made from its exports `m`."""
    program = (f"import{{build}}from'esbuild';const r=await build({{entryPoints:[{json.dumps(str(source))}],bundle:true,write:false,format:'esm'}});"
               "const m=await import('data:text/javascript;base64,'+Buffer.from(r.outputFiles[0].contents).toString('base64'));"
               f"console.log(JSON.stringify({expression}))")
    out = subprocess.run(["node", "--input-type=module", "-e", program], cwd=folder, capture_output=True, encoding="utf8", check=True).stdout
    return json.loads(out)


def check_noisy_page(browser, tara):
    """Failures that repeat in the background neither push out the telling one nor disturb the reader."""
    with site({"/": html(FORM + tag(tara, "noisy"))}) as origin:
        tara.project("noisy", origin)
        visit = Visit(browser, expected=["status of (500|404|503)", "rusak", "Failed to fetch", "ERR_"])
        page = visit.open(origin)
        page.evaluate("""async () => {
            await fetch('/api/s500/bayar', {method: 'POST'});
            for (let i = 0; i < 12; i++) await fetch('/api/s404/notifications');
            for (const name of 'abcdefghijkl') await fetch('/api/s404/' + name);
            for (let i = 0; i < 3; i++) await fetch('http://localhost:1/collect').catch(() => {});
            setTimeout(() => { throw new TypeError('rusak'); });
            await new Promise(done => setTimeout(done, 100)); }""")
        visit.button.click()
        more = visit.frame.locator("form > details")
        more.locator("> summary").press("Enter")
        stack = more.get_by_text("Lokasi di kode")
        stack.press("Enter")
        expect(more.locator("pre")).to_be_visible()
        calm = "() => document.activeElement.textContent === 'Lokasi di kode' && document.activeElement.parentElement.open"
        assert visit.raw_frame().evaluate(calm)
        # A repeat changes nothing in the list. A new failure adds a line and leaves the reader where they are.
        page.evaluate("fetch('/api/s404/l')")
        page.wait_for_timeout(700)
        assert visit.raw_frame().evaluate(calm), "A repeated failure closed the details"
        page.evaluate("fetch('/api/s503/baru')")
        expect(more).to_contain_text("/api/s503/baru")
        assert visit.raw_frame().evaluate(calm), "A new failure closed the details"
        visit.frame.get_by_label("Apa yang terjadi?").fill("Tombol bayar gagal")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        found = [(r["method"], r["path"], r["status"]) for r in tara.last()[1]["requests"]]
        assert found[0] == ("POST", "/api/s500/bayar", 500) and len(found) == len(set(found)) == 10, found
        assert tara.one("SELECT signature FROM signals ORDER BY rowid DESC LIMIT 1")["signature"] == "POST /api/s500/bayar 500"
        visit.close()


def check_page_load(browser, tara):
    """The two optional codes from the installation page, as people paste them."""
    source = ROOT / "hub/src/snippets.ts"
    later = lambda origin, key: evaluate_ts(source, "m.afterLoad(" + json.dumps(
        [["src", origin + "/widget/v1.js"], ["data-site", "pk_" + key], ["crossorigin", ""], ["async", ""]]) + ")")
    early = evaluate_ts(source, "m.EARLY")
    crash = """<script>
      fetch('/api/s500/keranjang'); fetch('/api/s200/baik'); fetch('http://localhost:1/hilang'); fetch('/api/s502/lambat');
      const stop = new AbortController(); fetch('/lambat', {signal: stop.signal}).catch(() => {}); stop.abort();
      document.querySelector('#tidak-ada').onclick = null;</script>"""
    # A server that accepts the connection and never answers.
    with socket.create_server(("127.0.0.1", 0)) as silent:
        dead = f"http://127.0.0.1:{silent.getsockname()[1]}"
        plain = f'<script async crossorigin src="{dead}/widget/v1.js" data-site="pk_x"></script>'
        note = "<script>addEventListener('load', () => { window.loaded = true; })</script>"
        with site({"/": html(FORM + later(dead, "x"), note), "/plain": html(FORM + plain, note)}) as origin:
            for path, loaded in (("/", True), ("/plain", False)):
                visit = Visit(browser)
                visit.page.goto(origin + path, wait_until="commit")
                visit.page.wait_for_timeout(2500)
                assert visit.page.evaluate("!!window.loaded") is loaded, path
                visit.context.close()
    pages = {"/": html(FORM + crash + tag(tara, "early"), early), "/late": html(FORM + crash + later(tara.origin, "early"), early)}
    with site(pages) as origin:
        tara.project("early", origin)
        for path in pages:
            visit = Visit(browser, expected=["50[02]", "ERR_", "Failed to fetch", "Cannot set properties"])
            page = visit.page
            slow = []
            page.route("**/api/s502/lambat", lambda route: slow.append(route))
            visit.open(origin + path)
            slow[0].fulfill(status=502)  # It began before Tara started and fails after that.
            unhandled = page.evaluate("""async () => { let count = 0; addEventListener('unhandledrejection', () => count++);
                fetch('http://localhost:1/nanti'); await fetch('/api/s500/sesudah');
                await new Promise(done => setTimeout(done, 2600)); return count; }""")
            assert unhandled == 1, unhandled
            visit.button.click()
            visit.frame.get_by_label("Apa yang terjadi?").fill("Tombol bayar diam saja")
            visit.frame.get_by_role("button", name="Kirim laporan").click()
            expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
            signals = tara.last()[1]
            assert sorted((r["path"], r["status"]) for r in signals["requests"]) == [
                ("/api/s500/keranjang", 500), ("/api/s500/sesudah", 500), ("/api/s502/lambat", 502), ("/hilang", 0), ("/nanti", 0)], signals["requests"]
            messages = [e["message"] for e in signals["errors"]]
            assert any("Cannot set properties of null" in m for m in messages) and len(messages) == 2, messages
            assert "taraFetch" not in json.dumps(signals) and tara.one(
                "SELECT signature FROM signals ORDER BY rowid DESC LIMIT 1")["signature"] == "GET /api/s500/keranjang 500"
            visit.close()


def check_beside_the_page(browser, tara):
    """The panel next to things that the page opens, closes and removes."""
    body = """<div id="cart">Keranjang</div><dialog id="pay-box"><button id="report">Laporkan</button></dialog>"""
    with site({"/": html(FORM + body + tag(tara, "beside"))}) as origin:
        tara.project("beside", origin)
        visit = Visit(browser)
        page = visit.open(origin)
        page.evaluate("""() => { const hide = e => { if (e.key === 'Escape') document.querySelector('#cart').hidden = true; };
            for (const name of ['keyup', 'keydown']) document.addEventListener(name, hide);
            document.querySelector('#report').onclick = () => Tara.open(); }""")
        cart = page.locator("#cart")
        field = visit.frame.get_by_label("Apa yang terjadi?")
        # Escape closes one thing at a time, also when it is held down. The next Escape belongs to the page.
        for start in (field, page.locator("tara-widget header button")):
            visit.button.click()
            expect(field).to_be_focused()
            start.focus()
            page.keyboard.down("Escape")
            expect(visit.panel).to_be_hidden()
            page.wait_for_timeout(100)
            page.keyboard.down("Escape")
            page.keyboard.up("Escape")
            expect(cart).to_be_visible()
        page.keyboard.press("Escape")
        expect(cart).to_be_hidden()

        page.evaluate("document.querySelector('#pay-box').showModal()")
        page.click("#report")
        expect(field).to_be_focused()
        page.keyboard.type("Pembayaran berhenti")
        expect(field).to_have_value("Pembayaran berhenti")
        visit.shot("over-modal")
        page.keyboard.press("Escape")
        expect(visit.panel).to_be_hidden()
        expect(page.locator("#report")).to_be_focused()
        page.evaluate("document.querySelector('#pay-box').close()")

        # A framework may render the whole document again. A page that keeps removing the button wins.
        gone = "async () => { document.querySelector('tara-widget').remove(); await new Promise(done => setTimeout(done, 50)); return document.querySelectorAll('tara-widget').length; }"
        assert [page.evaluate(gone) for _ in range(6)] == [1, 1, 1, 1, 1, 0]
        page.evaluate("Tara.remove()")
        visit.open(origin)
        page.evaluate("Tara.remove()")
        page.wait_for_timeout(50)
        assert page.locator("tara-widget").count() == 0
        visit.close()


def check_ignored_identity(browser, tara):
    """A token that the server does not accept names nobody, so the form must not say that it does."""
    for key, secret in (("noid", None), ("otherid", "o" * 40)):
        with site({"/": html(FORM + tag(tara, key))}) as origin:
            tara.project(key, origin, secret=secret)
            visit = Visit(browser, expected=["401"])
            page = visit.open(origin)
            page.evaluate("t => Tara.identify(async () => t)", jwt("pk_" + key, "ani", "Ani"))
            visit.button.click()
            name = visit.frame.get_by_label("Nama (boleh kosong)")
            page.wait_for_timeout(500)
            expect(name).to_be_visible()
            visit.frame.get_by_text("Yang ikut dikirim").click()
            expect(visit.frame.locator("form dl")).not_to_contain_text("Akun")
            name.fill("Ani")
            visit.frame.get_by_label("Apa yang terjadi?").fill("Tidak bisa bayar")
            visit.frame.get_by_role("button", name="Kirim laporan").click()
            expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
            row = tara.last()[0]
            assert (row["reporter_sub"], row["reporter_name"]) == (None, "Ani"), dict(row)
            visit.close()


def check_account_changes(browser, tara):
    """The app changes the account by itself, or needs time to say who is here."""
    ani, budi = jwt("pk_change", "ani", "Ani"), jwt("pk_change", "budi", "Budi")
    ask = """delay => { window.asked = 0; Tara.identify(async () => { asked++; await new Promise(done => setTimeout(done, delay)); return window.who ?? null; }); }"""
    label = "Apa yang terjadi?"
    with site({"/": html(FORM + tag(tara, "change"))}) as origin:
        tara.project("change", origin, secret=IDENTITY)
        visit = Visit(browser)
        page = visit.open(origin)
        field, contact, main = visit.frame.get_by_label(label), visit.frame.get_by_label("Kontak (boleh kosong)"), visit.frame.locator("main")
        name = visit.frame.get_by_label("Nama (boleh kosong)")

        def again(who, delay=0):
            page.keyboard.press("Escape")
            expect(visit.panel).to_be_hidden()
            page.evaluate("who => { window.who = who; }", who)
            if delay:
                page.evaluate(ask, delay)
                page.wait_for_timeout(delay + 200)
            visit.button.click()

        page.evaluate("who => { window.who = who; }", ani)
        page.evaluate(ask, 0)
        visit.button.click()
        expect(name).to_be_hidden()
        field.fill("Gaji saya salah")
        contact.fill("ani@kantor.example")
        page.wait_for_timeout(200)
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()

        # The same person comes back to the receipt. For the next one it is out of sight before the page answers.
        again(ani, 700)
        expect(main).to_be_hidden()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        again(budi)
        page.wait_for_timeout(150)
        expect(main).to_be_hidden()
        expect(field).to_be_focused()
        expect(main).not_to_contain_text("Gaji saya")
        expect(contact).to_have_value("")
        # What Budi writes while the page is still being asked is his, and it arrives.
        again(ani)
        expect(visit.frame.get_by_text("Gaji saya salah")).to_be_visible()
        again(budi)
        field.fill("Tulisan Budi")
        page.wait_for_timeout(900)
        expect(field).to_have_value("Tulisan Budi")
        expect(main).not_to_contain_text("Gaji saya")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible(timeout=9000)
        row = tara.last()[0]
        assert (row["message"], row["reporter_sub"]) == ("Tulisan Budi", "budi")

        # Unsent words and the cursor survive closing the panel, for the same person and when the page cannot say.
        visit.frame.get_by_role("button", name="Tulis laporan lain").click()
        page.wait_for_timeout(1000)
        field.fill("Draf Budi")
        contact.fill("budi@kantor.example")
        again(budi)
        expect(field).to_have_value("Draf Budi")
        expect(contact).to_have_value("budi@kantor.example")
        page.evaluate("Tara.identify(() => { throw new Error('x'); })")
        again(budi)
        page.wait_for_timeout(300)
        expect(field).to_have_value("Draf Budi")
        page.evaluate("Tara.logout()")
        expect(field).to_have_value("")
        visit.close()

        # After a page load, a stored draft waits for its owner.
        visit = Visit(browser)
        page = visit.open(origin)
        field, contact = visit.frame.get_by_label(label), visit.frame.get_by_label("Kontak (boleh kosong)")
        name = visit.frame.get_by_label("Nama (boleh kosong)")
        load = lambda: (page.reload(), page.wait_for_function("!!window.Tara"))
        identify = "([who, delay]) => Tara.identify(() => new Promise(done => setTimeout(done, delay, who)))"
        page.evaluate(identify, [ani, 0])
        visit.button.click()
        expect(name).to_be_hidden()
        field.fill("Draf Ani")
        contact.fill("ani@kantor.example")
        # The panel opens before the app has said anything. Her words come back as soon as it does.
        load()
        visit.button.click()
        expect(field).to_be_focused()
        page.wait_for_timeout(300)
        expect(field).to_have_value("")
        page.evaluate(identify, [ani, 0])
        expect(field).to_have_value("Draf Ani")
        expect(contact).to_have_value("ani@kantor.example")
        expect(field).to_be_focused()
        # Budi never sees them, and keeps what he wrote before the app named him.
        load()
        page.evaluate(identify, [budi, 1200])
        visit.button.click()
        expect(field).to_be_focused()
        expect(field).to_have_value("")
        expect(contact).to_have_value("")
        field.fill("Tulisan Budi")
        expect(name).to_be_hidden()
        expect(field).to_have_value("Tulisan Budi")
        expect(field).to_be_focused()
        assert "Ani" not in visit.raw_frame().evaluate("JSON.stringify(sessionStorage)")
        visit.close()


def check_odd_details(browser, tara):
    """Unusual technical details must neither block a report nor look like a fault of the page."""
    page_text = html(FORM + tag(tara, "odd")).replace("Bayar pesanan</title>", "a" * 199 + "\U0001f600 judul</title>")
    with site({"/": page_text}) as origin:
        tara.project("odd", origin)
        visit = Visit(browser, expected=["999", "ResizeObserver", "bbb"])
        page = visit.open(origin)
        noticed = page.evaluate("""async () => {
            let count = 0;
            addEventListener('error', e => { if (e.message.startsWith('ResizeObserver')) count++; });
            const box = document.body.appendChild(document.createElement('div'));
            let left = 5;
            new ResizeObserver(() => { if (left--) box.style.height = box.offsetHeight + 10 + 'px'; }).observe(box);
            await fetch('/api/s999/x');
            setTimeout(() => { throw new Error('b'.repeat(292) + String.fromCodePoint(0x1f600) + ' akhir'); });
            await new Promise(done => setTimeout(done, 400));
            return count; }""")
        assert noticed, "The browser did not report the harmless notice"
        visit.button.click()
        # Looked at in the form, because the server drops both as well.
        details = visit.frame.locator("form > details")
        expect(details).to_contain_text("bbb")
        expect(details).not_to_contain_text("ResizeObserver")
        expect(details).not_to_contain_text("s999")
        visit.frame.get_by_label("Apa yang terjadi?").fill("Tidak bisa bayar")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        signals = tara.last()[1]
        assert signals["title"] == "a" * 199 and signals["requests"] == [], signals
        assert [e["message"] for e in signals["errors"]] == ["Error: " + "b" * 292], signals
        visit.close()


def check_strict_csp(browser, tara):
    policy = (f"default-src 'none'; script-src {tara.origin}; frame-src {tara.origin}; img-src data:; "
              "require-trusted-types-for 'script'; trusted-types 'none'")
    with site({"/": html(FORM + tag(tara, "csp", 'data-position="kiri" data-label="Ada kendala?"'))},
              {"Content-Security-Policy": policy, "Referrer-Policy": "no-referrer"}) as origin:
        tara.project("csp", origin)
        visit = Visit(browser, color_scheme="dark")
        page = visit.open(origin)
        box = visit.button.bounding_box()
        assert box["x"] < 40 and box["height"] >= 44 and visit.button.inner_text() == "Ada kendala?"
        assert visit.button.evaluate("b => getComputedStyle(b).backgroundColor") == "rgb(33, 78, 215)"
        visit.button.click()
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_be_focused()
        visit.shot("form-dark")
        audit(visit.raw_frame(), "dark form")
        visit.frame.get_by_label("Apa yang terjadi?").fill("Tidak bisa masuk")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        visit.shot("receipt-dark")
        audit(visit.raw_frame(), "dark receipt")
        visit.close()
    # A policy that forbids the frame still leaves a way to report.
    with site({"/": html(FORM + tag(tara, "csp2"))},
              {"Content-Security-Policy": f"default-src 'none'; script-src {tara.origin}; img-src data:"}) as origin:
        tara.project("csp2", origin)
        visit = Visit(browser, expected=["Content Security Policy"])
        visit.open(origin)
        visit.button.click()
        link = visit.panel.get_by_role("link", name="Buka di halaman baru")
        expect(link).to_be_visible(timeout=12000)
        assert link.get_attribute("href") == tara.origin + "/r/pk_csp2"
        expect(visit.panel).to_contain_text("Formulir belum bisa dibuka di sini.")
        expect(visit.panel).not_to_contain_text("koneksi")
        visit.close()


def check_hostile_host(browser, tara):
    css = """body, body *, tara-widget { transform: rotate(3deg) !important; font-size: 40px !important; }
      tara-widget, div, button, dialog, iframe { display: none !important; opacity: 0 !important; visibility: hidden !important;
        position: static !important; filter: blur(4px) !important; pointer-events: none !important; }
      html { display: grid; gap: 50px; }"""
    head = """<link rel="stylesheet" href="/bad.css"><script>
      const real = window.fetch; window.calls = [];
      window.fetch = function (...args) { calls.push(args.length); const p = real.apply(this, args); p.cancel = () => 'batal'; return p; };
      Object.defineProperty(window, 'Tara', {value: undefined, writable: true, configurable: true});
      addEventListener('keydown', e => { window.keys = (window.keys || 0) + 1; });
      window.addEventListener('message', e => { window.heard = (window.heard || 0) + 1; });
    </script>"""
    with site({"/": html(FORM + tag(tara, "bad"), head), "/bad.css": css}) as origin:
        tara.project("bad", origin)
        visit = Visit(browser, expected=["500"])
        page = visit.open(origin)
        before = page.evaluate("document.querySelector('main').getBoundingClientRect().toJSON()")
        expect(visit.button).to_be_visible()
        assert visit.button.evaluate("b => getComputedStyle(b).fontSize") == "15px"
        assert (edge := visit.button.evaluate("b => { const r = b.getBoundingClientRect(); return [innerWidth, document.documentElement.clientWidth, r.right]; }")) and edge[2] in (edge[0] - 16, edge[1] - 16), edge
        # The page's own patched promise comes back untouched, with its extra method.
        kept = page.evaluate("""async () => { const p = fetch('/api/s500/x'); const c = p.cancel(); return [c, (await p).status, calls]; }""")
        assert kept == ["batal", 500, [1]], kept
        page.evaluate("Tara.open()")
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_be_focused()
        page.locator("tara-widget header button").focus()
        page.keyboard.press("Escape")
        expect(visit.panel).to_be_hidden()
        assert page.evaluate("window.keys") is None, "Keys in the panel reached the page"
        # Messages that only look like Tara's are ignored.
        page.evaluate("Tara.open()")
        page.evaluate("postMessage({source: 'tara', v: 1, type: 'close'}, '*')")
        page.wait_for_timeout(100)
        expect(visit.panel).to_be_visible()
        expect(visit.button).to_be_hidden()
        assert page.evaluate("document.querySelector('main').getBoundingClientRect().toJSON()") == before, "The page moved"
        visit.shot("hostile-css")
        visit.close()


def check_refused_and_offline(browser, tara):
    tara.project("refused", "https://toko.example")
    with site({"/": html(FORM + tag(tara, "refused"))}) as origin:
        visit = Visit(browser, expected=["403"])
        visit.open(origin)
        visit.button.click()
        expect(visit.frame.get_by_role("heading", name="Formulir belum aktif di alamat ini")).to_be_visible()
        assert visit.frame.locator("form, input, textarea").count() == 0
        assert tara.one("SELECT refused_origin FROM installs WHERE project_id='refused'")["refused_origin"] == origin
        visit.shot("refused")
        audit(visit.raw_frame(), "refused")
        visit.raw_frame().locator("body").press("Escape")
        expect(visit.panel).to_be_hidden()
        # Reports switched off: the button stays, and the panel says why there is no form.
        with tara.db.write() as db:
            db.execute("UPDATE projects SET key_active=0 WHERE id='refused'")
        visit.open(origin)
        visit.button.click()
        expect(visit.frame.get_by_role("heading", name="Formulir laporan tidak aktif")).to_be_visible()
        visit.close()
    with site({"/": html(FORM + tag(tara, "off", 'data-capture="off"'))}) as origin:
        tara.project("off", origin)
        visit = Visit(browser, expected=["ERR_CONNECTION_REFUSED", "ERR_CONNECTION_RESET", "Failed to load resource"])
        page = visit.open(origin)
        assert page.evaluate("/native/.test(fetch) && /native/.test(XMLHttpRequest.prototype.open)")
        tara.stop()
        visit.button.click()
        again = visit.panel.get_by_role("button", name="Coba lagi")
        expect(again).to_be_visible(timeout=12000)
        page.fill("#address", "tetap bisa diisi")
        visit.shot("offline")
        audit(page, "offline")
        tara.start()
        again.click()
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_be_focused()
        visit.close()
    with site({"/": html(FORM + '<script async src="http://127.0.0.1:1/widget/v1.js" data-site="pk_x"></script>')}) as origin:
        visit = Visit(browser, expected=["ERR_CONNECTION_REFUSED", "ERR_UNSAFE_PORT"])
        visit.page.goto(origin)
        assert visit.page.evaluate("typeof Tara") == "undefined"
        visit.close()


def check_phone(browser, tara):
    with site({"/": html(FORM + tag(tara, "phone"))}) as origin:
        tara.project("phone", origin)
        # Scale 1: with an emulated scale of 2, Chrome halves the width of every cross-origin iframe, also without Tara.
        visit = Visit(browser, viewport={"width": 320, "height": 640}, has_touch=True, is_mobile=True)
        page = visit.open(origin)
        visit.shot("phone-button")
        visit.button.tap()
        expect(visit.frame.get_by_label("Apa yang terjadi?")).to_be_focused()
        box = visit.panel.bounding_box()
        assert (box["x"], box["y"], box["width"], box["height"]) == (0, 0, 320, 640), box
        visit.shot("phone-form")
        wide(page), wide(visit.raw_frame())
        small = visit.raw_frame().evaluate("""() => [...document.querySelectorAll('button,input:not([type=checkbox]),textarea,summary')]
            .filter(e => e.offsetParent && e.getBoundingClientRect().height < 43.5).map(e => e.outerHTML.slice(0, 80))""")
        assert not small, small
        visit.shot("phone-form")
        visit.frame.get_by_label("Apa yang terjadi?").fill("Halaman akun kosong " + "a" * 60)
        visit.frame.get_by_role("button", name="Kirim laporan").tap()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        wide(visit.raw_frame())
        visit.shot("phone-receipt")
        page.locator("tara-widget header button").tap()
        expect(visit.panel).to_be_hidden()
        visit.close()


def check_hosted(browser, tara):
    tara.project("host", "https://toko.example")
    visit = Visit(browser, expected=["404"])
    page = visit.page
    page.goto(tara.origin + "/r/pk_host")
    page.wait_for_selector("#message")
    visit.shot("hosted")
    audit(page, "hosted")
    # Nothing typed is lost on a reload.
    page.get_by_label("Apa yang terjadi?").fill("Situsnya tidak terbuka")
    page.reload()
    expect(page.get_by_label("Apa yang terjadi?")).to_have_value("Situsnya tidak terbuka")
    page.get_by_role("button", name="Kirim laporan").click()
    expect(page.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
    receipt = page.evaluate("JSON.parse(localStorage['tara:receipts'])[0].receipt")
    with tara.db.write() as db:
        db.execute("UPDATE tickets SET question='where' WHERE project_id='host'")
        flow.set_ticket(db, time.time(), tara.last()[0]["id"], "question")
    page.goto(tara.origin + "/t/#" + receipt)
    page.get_by_label("Di bagian mana masalahnya muncul?").fill("Halaman masuk")
    visit.shot("receipt-page")
    audit(page, "receipt page")
    page.keyboard.press("Enter")
    expect(page.locator(".thread")).to_contain_text("Halaman masuk")
    expect(page).to_have_title("Laporanmu di Toko Melati")
    expect(page.locator(".number")).to_contain_text("Untuk Toko Melati, dikirim")
    page.goto(tara.origin + "/t/#" + "x" * 43)
    expect(page.get_by_role("heading", name="Laporan tidak ditemukan")).to_be_visible()
    page.goto(tara.origin + "/t/")
    page.reload()
    expect(page.get_by_role("heading", name="Buka tautan laporanmu")).to_be_visible()
    audit(page, "empty receipt page")
    assert not visit.context.cookies(), "Intake must not set cookies"
    visit.close()
    # A browser that blocks storage can still report.
    visit = Visit(browser)
    visit.context.add_init_script("for (const n of ['localStorage','sessionStorage']) Object.defineProperty(window, n, {get() { throw new Error('blokir'); }})")
    visit.page.goto(tara.origin + "/r/pk_host")
    visit.page.get_by_label("Apa yang terjadi?").fill("Tanpa penyimpanan")
    visit.page.get_by_role("button", name="Kirim laporan").click()
    expect(visit.page.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
    expect(visit.page.locator("main")).to_contain_text("Untuk melihat jawabannya, simpan tautan laporan ini.")
    expect(visit.page.locator("main")).not_to_contain_text("di peramban yang sama")
    visit.close()


CHECKOUT = "export function checkout(cart) {\n  const total = cart.items.reduce((sum, i) => sum + i.price * i.quantity, 0);\n%s}\n"


def check_sample(browser, tara):
    """The real sample files when they exist, a small stand-in otherwise."""
    real = (sample.SAMPLE / "repo/src/checkout.js").is_file() and (sample.SAMPLE / "fixed/checkout.js").is_file()
    with TemporaryDirectory() as folder:
        if not real:
            for name, line in (("repo/src", "cart.voucher.percent"), ("fixed", "(cart.voucher?.percent ?? 0)")):
                (Path(folder) / name).mkdir(parents=True)
                (Path(folder) / name / "checkout.js").write_text(CHECKOUT % f"  return {{ total: total - total * {line} / 100 }};\n")
            sample.SAMPLE = Path(folder)
        print("sample files:", "repository" if real else "stand-in")
        key = "shop-Zx81kd02LmQp77sTuVw"  # As long as a real site key.
        tara.project(key, sample=1)
        visit = Visit(browser, expected=["TypeError", "Cannot read properties"])
        page = visit.open(tara.origin + "/sample/pk_" + key)
        pay = page.get_by_role("button", name="Bayar")
        visit.shot("sample")
        audit(page, "sample")
        with page.expect_event("pageerror"):
            pay.click()
        visit.button.click()
        visit.frame.get_by_label("Apa yang terjadi?").fill("Tombol bayar tidak bereaksi")
        visit.frame.get_by_role("button", name="Kirim laporan").click()
        expect(visit.frame.get_by_role("heading", name="Laporanmu sudah masuk")).to_be_visible()
        row, signals = tara.last()
        assert row["project_id"] == key and signals["page"] == "/sample/:id"
        assert "/sample/:id/checkout.js:" in signals["errors"][0]["stack"], signals
        with tara.db.write() as db:
            problem = flow.to_problem(db, time.time(), db.execute("SELECT * FROM tickets WHERE id=?", (row["id"],)).fetchone(), title="Bayar gagal")
            flow.release(db, time.time(), db.execute("SELECT * FROM problems WHERE id=?", (problem,)).fetchone(), "Dewi")
        page.reload()
        pay.click()
        expect(page.locator(".result")).to_have_text("Pesanan diterima. Total Rp210.000.")
        page.get_by_label("Pakai voucher").check()
        pay.click()
        expect(page.locator(".result")).to_have_text("Pesanan diterima. Total Rp189.000.")
        visit.close()


def check_path_rules():
    """The browser and the server must agree on what identifies a person or a record."""
    paths = ["/", "", "/bayar", "/users/budi@x.id/orders/8812?a=1#b", "/a%40b", "/api/v1/x", "/v-12", "/reset/9f8e7d6c5b4a39281716",
             "/deadbeef", "/deadbee1", "/ord-1a2b", "/ab_x9y", "/index-BxK2f9.js", "/" + "x" * 25, "/a//b/", "/2024/12", "/x1234y", "/" + "ab/" * 200,
             "/reset-password/x7Kp2mQz9aLw", "/undangan/x7Kp2mQz9aLwB4cD", "/Magic/Zk8sQ1vN3xR7", "/reset/token=x7Kp2mQz9", "/reset;token=abcd",
             "/token/pendek", "/token/a1b2", "/verify/Login2FA.tsx", "/assets/checkout-BxK2f9.js", "/index-D4f8KzQ1.js", "/src/OrderV2Controller.php",
             "/produk/iPhone15Pro", "/reset-password/berhasil"]
    assert clean_path("/undangan/x7Kp2mQz9aLwB4cD") == "/undangan/:id" and clean_path("/index-D4f8KzQ1.js") == "/index-D4f8KzQ1.js"
    found = evaluate_ts(HERE / "src/clean.ts", f"{json.dumps(paths)}.map(m.cleanPath)")
    assert found == [clean_path(p) for p in paths], [pair for pair in zip(paths, found, map(clean_path, paths)) if pair[1] != pair[2]]


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    assert (HERE / "dist/v1.js").is_file(), "Run npm run build in widget/ first."
    only = sys.argv[1:]
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder, sync_playwright() as play:
        tara = Tara(folder)
        tara.start()
        for channel in ("chrome", "msedge", None):
            try:
                browser = play.chromium.launch(channel=channel)
                break
            except Exception:
                if channel is None:
                    raise
        for check in (check_plain, check_single_page_app, check_shared_computer, check_account_changes, check_ignored_identity, check_open_panel, check_noisy_page, check_page_load,
                      check_beside_the_page, check_odd_details, check_strict_csp, check_hostile_host, check_refused_and_offline,
                      check_phone, check_hosted, check_sample):
            if not only or check.__name__.removeprefix("check_") in only:
                began = time.time()
                check(browser, tara)
                print(f"PASS {check.__name__} ({time.time() - began:.1f}s)", flush=True)
        check_path_rules()
        print("PASS check_path_rules")
        browser.close()
        tara.stop()


if __name__ == "__main__":
    main()
