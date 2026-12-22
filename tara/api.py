"""Independent incident reporting portal, with private trial workspaces."""
import re
import secrets
import time
import unicodedata
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from shop.auth import Input, _check_origin
from shop.triage import scrub
from workapps.forms import Forms
from workapps.reports import PeriodChanged, Reports
from workapps.storage import connect
from .contracts import Target
from .engine import Engine, digest
from .scope import ScopeError

PREFIX = "/api/tara"
COOKIE = "tara_session"
LIFETIME = 14 * 86400


class Ticket(Input):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{8,80}$")
    project: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,38}$")
    message: str = Field(min_length=3, max_length=800)
    reference: str | None = Field(default=None, pattern=r"^FM-[0-9A-F]{10}$")


class Invitation(Input):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class Form(Input):
    topic: str = Field(max_length=80)


class Campaign(Input):
    name: str = Field(min_length=1, max_length=80)
    visits: int = Field(ge=0, le=9999999)
    signups: int = Field(ge=0, le=9999999)

    def row(self):
        # Preserve delimiters and newlines exactly. Reject unsafe spreadsheet inputs before storage.
        check = unicodedata.normalize("NFKC", self.name)
        if (not any(c.isalpha() for c in check) or "[disamarkan]" in scrub(check)
                or len(check.splitlines()) > 3 or check != check.strip()
                or not all(c.isalnum() or unicodedata.category(c).startswith("M")
                           or c in " ,.'\"&-()/\n" for c in check)
                or any(line.lstrip(" ,'\"").startswith("-") for line in check.splitlines())):
            raise ValueError("Gunakan nama contoh tanpa data pribadi, tautan, rumus atau spasi di ujung.")
        if self.signups > self.visits:
            raise ValueError("Jumlah pendaftaran melebihi jumlah kunjungan.")
        return [self.name, str(self.visits), str(self.signups)]


class NextReport(Input):
    period: int | None = Field(default=None, ge=1)
    campaign: Campaign | None = None


def register(app, data, settings, gateway, clock=None):
    clock = clock or time.time
    forms = Forms(data / "forms.db", clock=clock)
    reports = Reports(data / "reports.db")
    engine = Engine(data / "tara.db", {"forms": forms, "reports": reports}, settings,
                    gateway=gateway, clock=clock)
    router = APIRouter(prefix=PREFIX)

    def session(request, bootstrap=None):
        now = clock()
        raw = request.cookies.get(COOKIE, "")
        row = None
        if re.fullmatch(r"[a-zA-Z0-9_-]{43}", raw):
            with connect(engine.path) as db:
                row = db.execute("SELECT * FROM spaces WHERE session=? AND created>?",
                                 (digest(raw), now-LIFETIME)).fetchone()
        if not row:
            if bootstrap is None:
                raise HTTPException(401, "Sesi berakhir. Muat ulang halaman.")
            _check_origin(request, settings.secure)
            try:
                token, csrf, target = engine.provision()
            except OverflowError:
                raise HTTPException(429, "Ruang uji penuh. Coba lagi nanti.") from None
            bootstrap.set_cookie(COOKIE, token, max_age=LIFETIME, path=PREFIX,
                                 secure=settings.secure, httponly=True, samesite="strict")
            return target, csrf
        if request.method != "GET":
            _check_origin(request, settings.secure)
            csrf = request.headers.get("x-csrf-token", "")
            if (len(request.headers.getlist("x-csrf-token")) != 1 or not csrf.isascii()
                    or not secrets.compare_digest(csrf, row["csrf"])):
                raise HTTPException(403, "Sesi berubah. Muat ulang halaman.")
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                raise HTTPException(415, "Gunakan format JSON.")
            with connect(engine.path, write=True) as db:
                hits = db.execute("""UPDATE spaces SET
                    hits=CASE WHEN window<=? THEN 1 ELSE hits+1 END,
                    window=CASE WHEN window<=? THEN ? ELSE window END WHERE id=? RETURNING hits""",
                                  (now, now, now+60, row["id"])).fetchone()[0]
                if hits > 60:
                    raise HTTPException(429, "Terlalu banyak permintaan. Tunggu sebentar.")
        return Target(row["org"], row["id"]), row["csrf"]

    def current(request: Request):
        return session(request)[0]

    @router.get("/session")
    def start(request: Request, response: Response):
        _, csrf = session(request, response)
        return {"csrf": csrf, "projects": engine.projects_for()}

    @router.post("/invites")
    def invite(_: Input, actor=Depends(current)):
        try:
            return {"code": engine.invite(actor), "expires_in": 900}
        except OverflowError:
            raise HTTPException(429, "Sudah ada sepuluh undangan aktif. Coba lagi nanti.") from None

    @router.post("/join")
    def join(item: Invitation, response: Response, actor=Depends(current)):
        try:
            token, csrf = engine.join(actor, item.code)
        except LookupError:
            raise HTTPException(404, "Tautan tidak berlaku atau sudah digunakan.") from None
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        except OverflowError:
            raise HTTPException(409, "Ruang uji sudah penuh.") from None
        response.set_cookie(COOKIE, token, max_age=LIFETIME, path=PREFIX,
                            secure=settings.secure, httponly=True, samesite="strict")
        return {"csrf": csrf, "projects": engine.projects_for()}

    @router.get("/tickets")
    def tickets(actor=Depends(current)):
        return engine.list(actor)

    @router.get("/tickets/{number}")
    def read(number: str, actor=Depends(current)):
        try:
            return engine.ticket(actor, number)
        except LookupError:
            raise HTTPException(404, "Tiket tidak ditemukan.") from None

    @router.post("/tickets")
    def submit(item: Ticket, actor=Depends(current)):
        try:
            return engine.submit(actor, item.request_id, item.project, item.message, item.reference)
        except LookupError:
            raise HTTPException(404, "Aplikasi atau referensi tidak ditemukan.") from None
        except ScopeError as exc:
            return JSONResponse({"detail": str(exc), "clarification": exc.clarification}, status_code=422)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except OverflowError:
            raise HTTPException(429, "Terlalu banyak laporan. Tunggu satu menit.") from None

    @router.get("/projects/forms")
    def form(actor=Depends(current)):
        return forms.page(actor)

    @router.post("/projects/forms")
    def send(item: Form, actor=Depends(current)):
        try:
            status, body = forms.send(actor, item.topic)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return JSONResponse(body, status_code=status)

    @router.get("/projects/reports")
    def report(actor=Depends(current)):
        return reports.page(actor)

    @router.post("/projects/reports/generate")
    def generate(item: NextReport, actor=Depends(current)):
        try:
            if item.campaign and item.period is None:
                raise ValueError("Pilih periode laporan.")
            entry = item.campaign.row() if item.campaign else None
            return reports.generate(actor, expected=item.period, entry=entry)
        except PeriodChanged as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/projects/reports/file")
    def download(period: int | None = None, actor=Depends(current)):
        try:
            return Response(reports.file(actor, expected=period), media_type="text/csv",
                            headers={"Content-Disposition": 'attachment; filename="laporan-mingguan.csv"'})
        except PeriodChanged as exc:
            raise HTTPException(409, str(exc)) from None
        except FileNotFoundError:
            raise HTTPException(409, "Ekspor laporan gagal. Berkas belum dapat diunduh.") from None

    app.include_router(router)
    portal = Path(__file__).resolve().parents[1] / "portal" / "dist"
    if (portal / "index.html").is_file():
        app.mount("/tara", StaticFiles(directory=portal, html=True), name="tara")
    app.state.tara = engine
    return engine
