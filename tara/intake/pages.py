"""HTML shells, built assets and their security headers. All text and behaviour of the forms lives in widget/."""
import html
import json
import re
from urllib.parse import urlsplit

from fastapi.responses import HTMLResponse, Response

from tara.core.settings import ROOT, origin_of
from tara.core.web import Refused, sign_frame

from .reports import HOSTED, project, refuse_origin

DIST = ROOT / "widget" / "dist"
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
         ".json": "application/json"}
# Public files without personal data. Host pages need these two headers for integrity checks and isolation.
PUBLIC = {"Access-Control-Allow-Origin": "*", "Cross-Origin-Resource-Policy": "cross-origin"}
FOREVER = {"Cache-Control": "public, max-age=31536000, immutable"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; {extra}"
       "base-uri 'none'; form-action 'none'; frame-ancestors {ancestors}")


def asset(folder, name, headers):
    path = folder / name
    if not path.is_file():
        raise Refused(404, "Berkas tidak ditemukan.")
    return Response(path.read_bytes(), media_type=TYPES[path.suffix], headers=headers)


def loader(name):
    if not re.fullmatch(r"v1\.js|\d+\.\d+\.\d+\.js", name):
        raise Refused(404, "Berkas tidak ditemukan.")
    return asset(DIST, name, PUBLIC if name == "v1.js" else {**PUBLIC, **FOREVER})


def bundle(name):
    if not re.fullmatch(r"[a-z]+-[A-Za-z0-9]{6,20}\.(?:js|css|svg)", name):
        raise Refused(404, "Berkas tidak ditemukan.")
    return asset(DIST / "assets", name, {**PUBLIC, **FOREVER})


def _names():
    try:
        return json.loads((DIST / "assets.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Refused(503, "Formulir belum tersedia. Jalankan npm run build di folder widget.") from None


def shell(title, boot, *, status=200, ancestors="'none'", script="form", extra="", tail=""):
    """boot travels in an attribute, so the page needs no inline script."""
    names = _names()
    body = f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex">
<title>{html.escape(title)}</title>
<link rel="icon" href="/widget/assets/{names['mark.svg']}">
<link rel="stylesheet" href="/widget/assets/{names[script + '.css']}">
<script type="module" src="/widget/assets/{names[script + '.js']}"></script>
</head>
<body data-mode="{html.escape(boot['mode'])}">
<main id="app" data-boot="{html.escape(json.dumps(boot, ensure_ascii=False), quote=True)}">
{boot_text(boot)}
</main>
{tail}</body>
</html>
"""
    return HTMLResponse(body, status, headers={
        "Content-Security-Policy": CSP.format(ancestors=ancestors, extra=extra),
        "Cross-Origin-Resource-Policy": "cross-origin" if boot["mode"] in ("frame", "closed") else "same-origin",
        "Cross-Origin-Embedder-Policy": "require-corp"})


def boot_text(boot):
    if boot["mode"] == "closed":
        link = (f'<p><a href="{html.escape(boot["link"])}" target="_blank" rel="noopener">Buka formulir di halaman baru</a></p>'
                if boot.get("link") else "")
        return f'<h1>{html.escape(boot["heading"])}</h1>\n<p>{html.escape(boot["text"])}</p>\n{link}'
    return "<noscript><p>Aktifkan JavaScript di peramban ini untuk menulis laporan.</p></noscript>"


def closed(heading, text, *, origin="", link=None, status=403):
    """A page without a form. Any site may frame it, so that the explanation can appear where the button is."""
    return shell(heading, {"mode": "closed", "origin": origin, "heading": heading, "text": text, "link": link},
                 status=status, ancestors="*")


def inactive(origin=""):
    return closed("Formulir laporan tidak aktif", "Hubungi petugas atau pengelola situs ini langsung.", origin=origin)


def referer_origin(request):
    try:
        parts = urlsplit(request.headers.get("referer", "")[:2000])
        return origin_of(f"{parts.scheme}://{parts.netloc}")
    except ValueError:
        return None


def frame(ctx, key, site_key, request):
    origin = referer_origin(request)
    with ctx.db.read() as db:
        try:
            site = project(db, site_key)
        except Refused:
            # Without the origin the loader never hears from this page and blames the connection.
            return inactive(origin or "")
        allowed = [r["origin"] for r in db.execute("SELECT origin FROM origins WHERE project_id=? ORDER BY position",
                                                   (site["id"],))]
    if site["sample"] and ctx.settings.intake_origin not in allowed:
        allowed.append(ctx.settings.intake_origin)
    if origin is None:
        return closed("Formulir belum bisa dibuka di sini", "Peramban ini tidak menyebutkan alamat situsnya. "
                      "Kamu tetap bisa melapor lewat halaman terpisah.", link=f"/r/{site['site_key']}")
    if origin not in allowed:
        refuse_origin(ctx, site["id"], origin)
        return closed("Formulir belum aktif di alamat ini", "Pengelola situs perlu mendaftarkan alamat ini di Tara. "
                      "Sementara itu, hubungi petugasnya langsung.", origin=origin)
    return shell("Laporkan masalah", {
        "mode": "frame", "key": site["site_key"], "site": site["name"], "origin": origin,
        "capture": bool(site["capture_errors"]), "identity": bool(site["identity_secret"]),
        "token": sign_frame(key, site["site_key"], origin, ctx.clock()),
    }, ancestors=" ".join(allowed))


def hosted(ctx, key, site_key):
    with ctx.db.read() as db:
        try:
            site = project(db, site_key)
        except Refused:
            return inactive()
    return shell(f"Laporkan masalah di {site['name']}", {
        "mode": "hosted", "key": site["site_key"], "site": site["name"], "origin": "",
        "capture": False, "token": sign_frame(key, site["site_key"], HOSTED, ctx.clock())})


def receipt():
    return shell("Laporanmu", {"mode": "receipt"})
