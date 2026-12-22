"""The shop's web server. An unexpected error is written to the console and answered with status 500."""
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from toko import catalog, orders

PUBLIC = Path(__file__).with_name("public")
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}


def page(name):
    """Snippets that belong on every page, such as a support button, come from the file named in FOOTER_HTML."""
    text = (PUBLIC / name).read_text(encoding="utf-8")
    footer = Path(os.environ.get("FOOTER_HTML") or "-")
    if name.endswith(".html") and footer.is_file():
        text = text.replace("</body>", footer.read_text(encoding="utf-8") + "\n</body>")
    return text


class Handler(BaseHTTPRequestHandler):
    def send(self, status, content, kind="application/json"):
        body = (content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def answer(self, work):
        try:
            self.send(200, work())
        except orders.Refused as refusal:
            self.send(422, {"detail": str(refusal)})
        except Exception:
            traceback.print_exc()
            self.send(500, {"detail": "Pesanan belum bisa diproses."})

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/products":
            self.answer(lambda: {"products": catalog.PRODUCTS, "cities": sorted(catalog.CITIES)})
        elif path in FILES:
            name, kind = FILES[path]
            self.send(200, page(name), kind)
        else:
            self.send(404, {"detail": "Halaman tidak ada."})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.path != "/api/orders" or size > 10_000:
            return self.send(404, {"detail": "Halaman tidak ada."})
        data = self.rfile.read(size)
        self.answer(lambda: orders.place(data))

    def log_message(self, form, *values):
        print(self.command, self.path.split("?")[0], values[1] if len(values) > 1 else "", file=sys.stderr, flush=True)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT") or 5101)), Handler).serve_forever()
