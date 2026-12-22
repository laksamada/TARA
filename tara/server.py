"""Entry point. One process serves the staff site and the public reporting pages, told apart by Host."""
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException

from tara.ai import triage
from tara.ai.models import Models
from tara.analysis import run as analysis
from tara.core import flow, jobs
from tara.core.context import Context
from tara.core.db import Database
from tara.core.settings import ROOT, Settings
from tara.hub import alerts
from tara.hub import api as hub_api
from tara.intake import api as intake_api
from tara.repo.github import GitHub
from tara.repo.sources import open_source

LOG = logging.getLogger("tara")
DIST = ROOT / "hub" / "dist"
# First path segment of every public route. Used only when both sites share one address during local work.
PUBLIC = {"widget", "frame", "r", "t", "sample", "intake"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'")
STAFF = {"Content-Security-Policy": CSP, "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
         "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}
SENTENCES = {404: "Halaman tidak ditemukan.", 405: "Tindakan ini tidak tersedia di sini."}
BROKEN = "Ada gangguan di Tara. Coba lagi sebentar lagi."


def plain_errors(app):
    """The routers shape their own errors. This covers unknown paths and everything outside a route."""
    @app.exception_handler(HTTPException)
    async def refused(_, error):
        code = getattr(error, "code", None)
        detail = error.detail if code else SENTENCES.get(error.status_code, "Permintaan ini tidak bisa diproses.")
        return JSONResponse({"detail": detail} | ({"code": code} if code else {}), error.status_code, error.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(*_):
        return JSONResponse({"detail": "Isian belum sesuai."}, 422)

    @app.exception_handler(Exception)
    async def broken(*_):
        return JSONResponse({"detail": BROKEN}, 500)


class Pages(StaticFiles):
    """The compiled staff interface. Screens live in the URL fragment, so any page address opens the same file."""
    def lookup_path(self, path):
        try:
            return super().lookup_path(path)
        except PermissionError:
            raise
        except OSError:     # Windows reports an over-long or forbidden name this way.
            return "", None

    async def get_response(self, path, scope):
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or "." in path.rsplit("/", 1)[-1]:
                raise
            response = await super().get_response("index.html", scope)
        hashed = path.replace("\\", "/").startswith("assets/") and response.status_code in (200, 304)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if hashed else "no-cache"
        return response


def _bare():
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    plain_errors(app)
    return app


def staff_site(ctx, extra=()):
    app = _bare()
    app.include_router(hub_api.build(ctx))
    for router in extra:
        app.include_router(router)

    # Without this, an unknown API path would fall through to the page below.
    @app.api_route("/api/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
    def unknown(path: str):
        raise HTTPException(404)

    if (DIST / "index.html").is_file():
        app.mount("/", Pages(directory=DIST, html=True))
    else:
        @app.get("/")
        def unbuilt():
            return JSONResponse({"detail": "Halaman petugas belum dibuat. Jalankan npm run build di folder hub."}, 503)
    return app


def public_site(ctx):
    app = _bare()
    app.include_router(intake_api.build(ctx))
    return app


def with_headers(app, values):
    """Set headers outside the application, so that errors and static files carry them too."""
    async def wrapped(scope, receive, send):
        async def patched(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in values.items():
                    headers[name] = value
            await send(message)
        await app(scope, receive, patched)
    return wrapped


def tasks(ctx):
    """(task, pause in seconds). A task that returns something truthy runs again at once."""
    def housekeeping():
        with ctx.db.write() as db:
            flow.expire(db, ctx.clock())
            triage.unanswered(db, ctx.clock())
    work = lambda kind, module: lambda: jobs.work(ctx.db, kind, ctx.clock, lambda job: module.handle(ctx, job), module.failed)
    return [(work("triage", triage), .3), (work("analysis", analysis), .5), (lambda: alerts.pending(ctx), 2),
            (housekeeping, 3600)]


def announce(ctx):
    """What an operator needs to recognise a wrong setting. Never a key, a token or a customer's name."""
    if not LOG.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        LOG.addHandler(handler)
        LOG.setLevel(logging.INFO)
    settings = ctx.settings
    with ctx.db.read() as db:
        empty = db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
    LOG.info("Tara is ready. Staff site %s, public site %s. Triage route %s, code route %s, local repositories %s, "
             "GitHub %s, sign-up %s%s%s.", settings.hub_origin, settings.intake_origin, settings.triage_route,
             settings.cloud_route, "on" if settings.local_repos else "off", "on" if settings.github_ready else "off",
             "open" if settings.open_signup else "open for the first account" if empty else "by invitation", ", test kit" if settings.kit else "",
             ", STOP file present" if settings.stopped else "")
    if settings.secure and empty and not settings.open_signup:
        LOG.warning("There is no account yet. The first person who signs up becomes the owner.")
    if settings.secure and not settings.client_ip_header:
        LOG.warning("TARA_CLIENT_IP_HEADER is empty. Behind a proxy all visitors share one address and its limits, "
                    "so a few wrong passwords can block sign-in for everyone.")


def healthy(db):
    try:
        with db.read() as connection:
            connection.execute("SELECT count(*) FROM orgs").fetchone()
        return True
    except Exception as error:
        LOG.warning("Database check failed (%s)", type(error).__name__)
        return False


class Server:
    """The ASGI application. Tests may use ctx, for example to look into the database."""
    def __init__(self, ctx, kit=None):
        self.ctx, self.kit = ctx, kit
        always = {"X-Content-Type-Options": "nosniff"}
        if ctx.settings.secure:
            always["Strict-Transport-Security"] = "max-age=31536000"
        self.staff = with_headers(staff_site(ctx, [kit.router()] if kit else []), STAFF | always)
        self.public = with_headers(public_site(ctx), always)
        self.hosts = tuple(urlsplit(o).netloc for o in (ctx.settings.hub_origin, ctx.settings.intake_origin))
        self.lifespan = FastAPI(lifespan=self._life)

    @asynccontextmanager
    async def _life(self, _):
        workers = jobs.Workers(tasks(self.ctx) if self.ctx.settings.background else [])
        workers.start()
        if self.kit:
            await run_in_threadpool(self.kit.start)
        announce(self.ctx)
        try:
            yield
        finally:
            await run_in_threadpool(workers.close)
            if self.kit:
                await run_in_threadpool(self.kit.close)

    def site(self, scope):
        sent = Headers(scope=scope).getlist("host")
        host = sent[0].strip().lower() if len(sent) == 1 else ""
        host = host.removesuffix(":443" if self.ctx.settings.secure else ":80")
        staff, public = self.hosts
        if staff == public == host:
            return self.public if scope["path"].strip("/").split("/")[0] in PUBLIC else self.staff
        return {staff: self.staff, public: self.public}.get(host)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.lifespan(scope, receive, send)
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1000})
        if scope["path"] == "/health":
            # Hosting platforms check this under their own host name.
            ok = await run_in_threadpool(healthy, self.ctx.db)
            app = JSONResponse({"ok": ok, "service": "tara"}, 200 if ok else 503, {"Cache-Control": "no-store"})
        else:
            app = self.site(scope) or JSONResponse({"detail": "Alamat ini tidak dilayani server Tara."}, 421)
        await app(scope, receive, send)


def create_app(settings=None, *, clock=time.time, background=None):
    settings = settings or Settings.load()
    if background is not None:
        settings = replace(settings, background=background)
    db = Database(settings.database)
    ctx = Context(settings, db, clock, Models(settings, db, clock), open_source,
                  GitHub(settings, clock=clock) if settings.github_ready else None)
    kit = None
    if settings.kit:
        from kit.panel import Panel     # Not part of a deployed image. Settings refuse kit mode on a public address.
        kit = Panel(ctx)
    return Server(ctx, kit)
