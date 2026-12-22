import re
import threading
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from simulator import SimError

from .config import USERS
from .policy import visible
from .service import Change, Report, Service, SignIn, require
from .store import Capacity, Conflict


def error(code, message):
    return JSONResponse({"detail": message}, status_code=code)


def create_app(settings, service=None):
    svc = service or Service(settings)
    db = svc.store
    attempts = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app):
        thread = threading.Thread(target=svc.worker.run, name="ticket-worker", daemon=True)
        if settings.background:
            thread.start()
        yield
        if settings.background:
            svc.worker.stop.set()
            thread.join(timeout=23)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = svc

    @app.middleware("http")
    async def bounds(request: Request, call_next):
        if request.method == "POST":
            if (request.headers.get("sec-fetch-site") == "cross-site" or
                    request.headers.get("content-type", "").split(";")[0] != "application/json"):
                return error(403, "Permintaan tidak diizinkan.")
            size = request.headers.get("content-length", "")
            if not size.isdecimal() or len(size) > 6 or int(size) > 16000:
                return error(413, "Isi laporan terlalu panjang.")
            if settings.secure:
                ip = request.client.host if request.client else "unknown"
                recent = attempts[ip]
                now = monotonic()
                while recent and recent[0] <= now-60:
                    recent.popleft()
                if len(recent) >= 60:
                    return error(429, "Tunggu sebentar sebelum mencoba lagi.")
                recent.append(now)
        result = await call_next(request)
        if request.url.path.startswith("/api/"):
            result.headers["Cache-Control"] = "no-store"
        result.headers["X-Frame-Options"] = "DENY"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        return result

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(422, "Periksa kolom yang diisi lalu coba lagi.")

    @app.exception_handler(Conflict)
    async def stale(request, exc):
        return error(409, "Tiket sudah berubah. Buka kembali untuk melihat kabar terbaru.")

    @app.exception_handler(Capacity)
    async def limit(request, exc):
        return error(429, "Kuota tiket ruang simulasi ini sudah penuh.")

    @app.exception_handler(SimError)
    async def unavailable(request, exc):
        if exc.code == "NOT_READY":
            return error(409, "Laporan belum bisa diunduh.")
        return error(404, "Halaman tidak tersedia.")

    def auth(request):
        header = request.headers.get("authorization", "")
        token = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
        identity = db.identity(request.cookies.get("tara_space"), token)
        require(identity, "Sesi habis. Silakan buka ulang halaman.", 401)
        return identity

    def summary(space, actor, token):
        return {"token": token, "user": USERS[actor], "profiles": list(USERS.values()),
                "items": svc.sim.items(space, actor), "provider": settings.provider,
                "writes": settings.write_enabled}

    @app.get("/api/health")
    def health():
        return {"status": "ok", "simulation": True, "provider": settings.provider,
                "writes": settings.write_enabled}

    @app.post("/api/session")
    def enter(request: Request, response: Response, data: SignIn):
        require(data.actor in USERS, "Profil tidak tersedia.", 404)
        cookie, token, space = db.session(request.cookies.get("tara_space"), data.actor)
        svc.sim.seed(space)
        response.set_cookie("tara_space", cookie, secure=settings.secure, httponly=True, samesite="lax",
                            max_age=30*86400)
        return summary(space, data.actor, token)

    @app.get("/api/session")
    def profile(request: Request):
        return summary(*auth(request), request.headers["authorization"].removeprefix("Bearer "))

    @app.get("/api/items")
    def items(request: Request):
        return svc.sim.items(*auth(request))

    @app.get("/api/items/{ref}/output")
    def output(request: Request, ref: str):
        csv = svc.sim.output(*auth(request), ref)
        return Response(csv, media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="laporan-{ref}.csv"'})

    @app.post("/api/tickets", status_code=202)
    def submit(request: Request, report: Report):
        space, actor = auth(request)
        key = request.headers.get("idempotency-key", "")
        require(re.fullmatch(r"[\w.-]{8,100}", key, re.ASCII), "Kunci pengiriman tidak valid.", 422)
        return svc.view(svc.submit(space, actor, report, key), actor)

    @app.get("/api/tickets")
    def queue(request: Request, status: str | None = None, offset: int = 0, limit: int = 250):
        space, actor = auth(request)
        require(0 <= offset and 1 <= limit <= 250, "Halaman tidak tersedia.", 422)
        tickets = db.list(space, actor if not USERS[actor]["team"] else None)
        allowed = [t for t in tickets if visible(t, actor) and (not status or status == t.status)]
        return [svc.view(t, actor) for t in allowed[offset:offset+limit]]

    @app.get("/api/tickets/{tid}")
    def detail(request: Request, tid: str):
        space, actor = auth(request)
        return svc.view(svc.ticket(space, actor, tid), actor)

    @app.get("/api/tickets/{tid}/events")
    def timeline(request: Request, tid: str):
        return detail(request, tid)["events"]

    @app.post("/api/tickets/{tid}/{action}")
    def perform(request: Request, tid: str, action: str, change: Change):
        space, actor = auth(request)
        t = svc.change(space, actor, tid, action, change)
        if not visible(t, actor):
            return {"id": t.id, "status": t.status, "team": t.team, "transferred": True}
        return svc.view(t, actor)

    if (settings.web / "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.web, html=True), name="web")

    return app
