"""The built-in sample shop. Its checkout script is the file that the sample project's repository contains."""
import html

from fastapi.responses import Response

from tara.core.settings import ROOT
from tara.core.web import Refused

from .pages import TYPES, closed, shell

SAMPLE = ROOT / "tara" / "repo" / "sample"


def _site(db, site_key):
    return db.execute("SELECT id,name,site_key FROM projects WHERE site_key=? AND sample=1 AND key_active=1",
                      (site_key,)).fetchone()


def page(ctx, site_key):
    with ctx.db.read() as db:
        site = _site(db, site_key)
    if not site:
        return closed("Toko contoh tidak ditemukan", "Buka lagi dari proyek contoh di Tara.", status=404)
    key = html.escape(site["site_key"], quote=True)
    return shell(site["name"], {"mode": "sample", "site": site["name"], "script": f"/sample/{site['site_key']}/checkout.js"},
                 script="sample", extra="frame-src 'self'; ",
                 tail=f'<script async src="/widget/v1.js" data-site="{key}"></script>\n')


def checkout(ctx, site_key):
    with ctx.db.read() as db:
        site = _site(db, site_key)
        if not site:
            raise Refused(404, "Berkas tidak ditemukan.")
        fixed = db.execute("SELECT 1 FROM problems WHERE project_id=? AND status IN ('released','verified') LIMIT 1",
                           (site["id"],)).fetchone()
    path = SAMPLE / "fixed" / "checkout.js" if fixed else SAMPLE / "repo" / "src" / "checkout.js"
    if not path.is_file():
        raise Refused(404, "Berkas tidak ditemukan.")
    return Response(path.read_bytes(), media_type=TYPES[".js"])
