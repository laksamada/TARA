"""Request rules shared by every /api route: origin, JSON, size, plain error sentences and no caching."""
import html
import json
import logging
import re
from typing import Annotated

from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from pydantic import AfterValidator
from pydantic_core import PydanticCustomError
from starlette.exceptions import HTTPException

from tara.core.text import tidy
from tara.core.web import Refused, json_only, same_origin

LOG = logging.getLogger("tara")
BODY = 256 * 1024
NO_STORE = "private, no-store"
LABELS = {"email": "Email", "password": "Kata sandi", "current": "Kata sandi sekarang", "name": "Nama",
          "org": "Nama organisasi", "role": "Peran", "projects": "Daftar situs", "origin": "Alamat situs",
          "contact_id": "Penanggung jawab", "ticket_cap": "Batas laporan harian", "budget_usd": "Anggaran harian",
          "code_access": "Akses kode", "title": "Judul", "body": "Isi", "reason": "Alasan", "note": "Catatan",
          "text": "Traceback", "instruction": "Petunjuk", "version": "Versi", "confirm": "Nama situs",
          "url": "Alamat webhook", "path": "Folder repository", "branch": "Cabang", "to": "Tujuan"}


def refuse(sentence):
    raise PydanticCustomError("tara", "{sentence}", {"sentence": sentence})


def Text(label, low, high, *, lines=False):
    """Cleaned text with a length checked after cleaning, so invisible characters do not count."""
    def clean(value):
        value = tidy(value, lines=lines)
        if len(value) < low:
            refuse(f"{label} minimal {low} karakter.")
        if len(value) > high:
            refuse(f"{label} maksimal {high:,} karakter.".replace(",", "."))
        return value
    return Annotated[str, AfterValidator(clean)]


def _email(value):
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@<>\"',;:]{1,64}@[^\s@<>\"',;:]{1,190}\.[^\s@<>\"',;:.]{2,24}", value):
        refuse("Tulis alamat email yang benar.")
    return value


def _password(value):
    if not 10 <= len(value) <= 128:
        refuse("Kata sandi harus 10 sampai 128 karakter.")
    return value


Email = Annotated[str, AfterValidator(_email)]
Password = Annotated[str, AfterValidator(_password)]


def sentence(error):
    first = error.errors()[0]
    if first["type"] == "tara":
        return first["ctx"]["sentence"]
    names = [part for part in first["loc"][1:] if isinstance(part, str)]
    label = LABELS.get(names[0], "Isian") if names else "Isian"
    if first["type"] == "missing":
        return f"{label} wajib diisi."
    limits = first.get("ctx") or {}
    if "ge" in limits:
        return f"{label} paling kecil {limits['ge']}."
    if "le" in limits:
        return f"{label} paling besar {limits['le']}."
    return f"{label} belum sesuai."


def page(response):
    """GitHub sends people back to an API address. When that fails, they get a sentence and a way back."""
    text = html.escape(json.loads(response.body)["detail"])
    return HTMLResponse(f"""<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Tara</title></head>
<body style="font:1.1rem/1.5 system-ui,sans-serif;max-width:34rem;margin:15vh auto;padding:0 1.25rem">
<h1 style="font-size:1.5rem">Belum berhasil</h1><p>{text}</p><p><a href="/">Kembali ke Tara</a></p></body></html>""",
                        response.status_code)


def route_class(settings):
    """Guards live on the route itself, so a new route cannot forget them."""
    class Route(APIRoute):
        def get_route_handler(self):
            inner = super().get_route_handler()

            async def handler(request):
                try:
                    if request.method not in ("GET", "HEAD"):
                        same_origin(request, settings.hub_origin)
                        json_only(request)
                        request._body = await _body(request)
                    response = await inner(request)
                except RequestValidationError as error:
                    response = JSONResponse({"detail": sentence(error)}, 422)
                except HTTPException as error:
                    code = getattr(error, "code", None)
                    response = JSONResponse({"detail": error.detail} | ({"code": code} if code else {}),
                                            error.status_code, error.headers)
                except Exception:
                    LOG.exception("Request failed: %s %s", request.method, self.path)
                    response = JSONResponse({"detail": "Ada gangguan di Tara. Coba lagi sebentar lagi."}, 500)
                if response.status_code >= 400 and "text/html" in request.headers.get("accept", ""):
                    response = page(response)
                response.headers["Cache-Control"] = NO_STORE
                return response
            return handler
    return Route


async def _body(request):
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > BODY:
            raise Refused(413, "Isian terlalu besar.")
    try:
        # Lone surrogates are valid JSON escapes but cannot be hashed or stored.
        json.dumps(json.loads(data or b"{}"), ensure_ascii=False).encode()
    except (ValueError, RecursionError):
        raise Refused(422, "Permintaan tidak dapat dibaca.") from None
    return bytes(data)
