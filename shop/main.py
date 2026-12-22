"""Host the Tara portal, its example integrations and the independent Sela shop."""

import asyncio
import base64
import hashlib
import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.config import MODEL_ID, ROOT, Settings
from backend.gateway import Gateway
from tara.api import register as register_tara
from .commerce import Commerce
from .helpdesk import HelpDesk
from .jira import Jira

LOG = logging.getLogger("sela")


def settings_for(data, env, background=True):
    return Settings(
        tickets=data / "conversations.db", application=data / "sela.db", ledger=data / "usage.db",
        provider=env.get("MODEL_PROVIDER", "mock"), model=env.get("MODEL_ID", MODEL_ID),
        api_key=env.get("OPENROUTER_API_KEY", ""), budget=min(2.50, float(env.get("BUDGET_USD", "2.5"))),
        writes=env.get("WRITE_ENABLED", "false").lower() == "true", background=background,
        secure=bool(env.get("RAILWAY_ENVIRONMENT_ID")) or env.get("SECURE_COOKIES") == "true",
        web=ROOT / "storefront" / "out",
    )


def service_config():
    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    data = Path(env.get("DATA_DIR", ROOT / "var"))
    return data, env


def run_worker(stop, job, interval):
    while not stop.is_set():
        try:
            if job():
                continue
        except Exception as exc:
            LOG.warning("Worker paused (%s)", type(exc).__name__)
        stop.wait(interval)


def script_policy(index):
    hashes = set()
    if index.is_file():
        for script in re.findall(r"<script\b[^>]*>(.*?)</script>", index.read_text(encoding="utf8"), re.S):
            if script:
                digest = hashlib.sha256(script.encode("utf8")).digest()
                hashes.add("'sha256-" + base64.b64encode(digest).decode() + "'")
    return ("default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; script-src 'self' " + " ".join(sorted(hashes)))


def tara_widget(env):
    """The loader tag for the storefront and the policy additions it needs, or empty strings when Tara is not connected."""
    origin, key = env.get("TARA_WIDGET_ORIGIN", "").strip().rstrip("/"), env.get("TARA_SITE_KEY", "").strip()
    if not origin and not key:
        return "", "", ""
    # Both values end up inside a page and its security policy, so nothing but the expected shape may pass.
    if (not re.fullmatch(r"https://[a-z0-9.-]+(:\d+)?|http://(localhost|127\.0\.0\.1)(:\d+)?", origin)
            or not re.fullmatch(r"pk_[A-Za-z0-9_-]{10,60}", key)):
        raise ValueError("Set TARA_WIDGET_ORIGIN to an https origin and TARA_SITE_KEY to the site key, or leave both empty")
    return (f'<script src="{origin}/widget/v1.js" data-site="{key}" crossorigin async></script>',
            f" {origin}/widget/", f"; frame-src {origin}/frame/")


class Storefront(StaticFiles):
    """The exported pages, with the Tara loader added before </body> when a site key is configured."""
    def __init__(self, *, tag, policy, **options):
        super().__init__(**options)
        self.tag, self.policy = tag.encode(), policy

    async def get_response(self, path, scope):
        # A page that changes with the settings must not be answered from the date or tag of the file on disk.
        if self.tag:
            scope = {**scope, "headers": [(k, v) for k, v in scope["headers"] if k not in (b"if-none-match", b"if-modified-since", b"range")]}
        response = await super().get_response(path, scope)
        if not self.tag or not response.headers.get("content-type", "").startswith("text/html"):
            return response
        page = await asyncio.to_thread(Path(response.path).read_bytes)
        head, end, rest = page.rpartition(b"</body>")
        page = head + self.tag + end + rest if end else page + self.tag
        return Response(page, response.status_code, {"Content-Security-Policy": self.policy}, "text/html")


def create_app(data=None, settings=None, *, background=True, web=None, env=None,
               gateway=None, jira=None, clock=None):
    if data is None and env is None and settings is None:
        data, env = service_config()
    env = env or {}
    data = Path(data or (settings.tickets.parent if settings else env.get("DATA_DIR", ROOT / "var")))
    settings = settings or settings_for(data, env, background)
    web = Path(web or settings.web)
    shop = Commerce(settings.application, secure=settings.secure, **({"clock": clock} if clock else {}))
    jira = jira or Jira.from_env(env, data / "jira.db")
    if gateway is None and settings.provider == "openrouter":
        gateway = Gateway(settings)
    desk = HelpDesk(settings, shop, jira, gateway=gateway)
    policy = script_policy(web / "index.html")
    tag, scripts, frames = tara_widget(env)
    practice = env.get("TARA_PRACTICE", "on").lower() not in ("off", "false", "0")

    @asynccontextmanager
    async def lifespan(_):
        stop = threading.Event()
        jobs = [(desk.process_one, .30)]
        if engine:
            jobs.append((engine.process_one, .18))
        if jira.configured:
            jobs.append((jira.process_one, 2.0))
        threads = []
        if background and settings.background:
            for job, pause in jobs:
                t = threading.Thread(target=run_worker, args=(stop, job, pause), daemon=True)
                t.start()
                threads.append(t)
        try:
            yield
        finally:
            stop.set()
            for t in threads:
                await asyncio.to_thread(t.join, 5)

    app = FastAPI(lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None)
    app.state.shop = shop
    app.state.helpdesk = desk
    app.state.jira = jira

    @app.middleware("http")
    async def headers(request, call_next):
        response = None
        if request.method in ("PUT", "POST", "PATCH"):
            data = bytearray()
            async for part in request.stream():
                if len(data) + len(part) > 32768:
                    response = JSONResponse({"detail": "Isi permintaan terlalu panjang."}, 413)
                    break
                data.extend(part)
            if response is None:
                request._body = bytes(data)
        if response is None:
            response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        elif response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"
            response.headers.setdefault("Content-Security-Policy", policy)
        elif request.url.path.startswith("/_next/static/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_, __):
        return JSONResponse({"detail": "Cek lagi data yang diisi, lalu coba kembali."}, 422)

    @app.get("/health")
    @app.get("/api/health")
    def ready():
        with shop.connect() as db:
            ok = bool(db.execute("SELECT 1 FROM products WHERE active=1 LIMIT 1").fetchone())
        return JSONResponse({"ok": ok, "service": "sela"}, 200 if ok else 503)

    # Tara's older practice portal and its API at /tara. The shop itself does not need them.
    engine = register_tara(app, data, settings, gateway, clock) if practice else None
    if engine:
        engine.jira = jira
    app.include_router(shop.router)
    app.include_router(desk.router)
    if (web / "index.html").is_file():
        app.mount("/", Storefront(directory=web, html=True, tag=tag, policy=policy + scripts + frames), name="storefront")
    return app
