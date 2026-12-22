"""All staff routes under /api. The caller mounts the router on the hub origin."""
from fastapi import APIRouter

from tara.core.web import Refused

from . import accounts, problems, projects, proposals, repos, team, tickets, views
from .access import Gate
from .forms import route_class

PAGE = 50


def build(ctx):
    router = APIRouter(prefix="/api", route_class=route_class(ctx.settings))
    gate = Gate.build(ctx)
    for part in (accounts, team, projects, repos, tickets, problems, proposals):
        part.routes(router, ctx, gate)

    @router.get("/activity")
    def activity(who: gate.owner, before: str = ""):
        if before and not (before.isascii() and before.isdigit() and len(before) < 16):
            raise Refused(422, "Halaman berikutnya tidak dikenali. Muat ulang daftar.")
        with who.read() as db:
            rows = db.execute("SELECT * FROM audit WHERE org_id=? AND id<? ORDER BY id DESC LIMIT ?",
                              (who.org_id, int(before or 2**62), PAGE + 1)).fetchall()
        return {"items": [views.activity(row) for row in rows[:PAGE]],
                "next": str(rows[PAGE - 1]["id"]) if len(rows) > PAGE else None}

    return router
