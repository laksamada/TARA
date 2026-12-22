"""/api/kit: the switches behind the test panel. Mounted only in kit mode, which settings limit to this computer."""
import html
import re
from html.parser import HTMLParser
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import Field

from tara.core.web import Input, Refused
from tara.hub.access import Gate
from tara.hub.forms import route_class

from . import process
from .process import SITES, KitError, Sites

ATTRIBUTES = {"src", "data-site", "async", "defer", "crossorigin", "integrity", "data-label", "data-position", "data-capture"}


class Action(Input):
    action: Literal["release_fix", "change_code", "model_down", "model_up", "snippet"]
    site: Literal["a", "b", "c"] = "a"
    html: Annotated[str, Field(max_length=2000)] = ""


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.other = [], False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))

    def handle_endtag(self, tag):
        self.other |= tag != "script"

    def handle_data(self, data):
        self.other |= bool(data.strip())

    def handle_comment(self, data):
        self.other = True

    handle_decl = handle_pi = unknown_decl = handle_comment


def read_tag(text, origin):
    """Return the one accepted script tag, written again from its parts, or refuse."""
    if not text.strip():
        return ""
    wrong = Refused(422, f"Tempel satu tag script dari halaman Pasang di Tara. Alamatnya diawali {origin}/widget/.", "snippet")
    reader = _Reader()
    reader.feed(text)
    reader.close()
    if reader.other or len(reader.tags) != 1 or reader.tags[0][0] != "script" or not re.search(r"</script\s*>\s*$", text, re.I):
        raise wrong
    pairs = reader.tags[0][1]
    values = dict(pairs)
    if (len(values) != len(pairs) or not set(values) <= ATTRIBUTES
            or not re.fullmatch(re.escape(origin) + r"/widget/(?:v1|\d+\.\d+\.\d+)\.js", values.get("src") or "")
            or not re.fullmatch(r"pk_[A-Za-z0-9_-]{10,60}", values.get("data-site") or "")):
        raise wrong
    return "<script" + "".join(f" {name}" + ("" if value is None else f'="{html.escape(value)}"') for name, value in pairs) + "></script>"


class Panel:
    def __init__(self, ctx):
        if ctx.settings.local_repos is None:
            raise ValueError("Start the test kit with kit/start.ps1")
        self.ctx = ctx
        self.sites = Sites(ctx.settings.local_repos.parent, process.PORTS)

    def start(self):
        try:
            self.sites.start_all()
        except BaseException:
            self.sites.stop_all()
            raise

    def close(self):
        self.sites.stop_all()

    def approved(self, db, who, site):
        """The newest approved proposal that this person may see for the site's repository."""
        sql, values = who.scope(table="p")
        return db.execute(f"""SELECT p.id,p.diff FROM proposals p JOIN repos r ON r.project_id=p.project_id
            WHERE {sql} AND p.state='approved' AND r.kind='local' AND r.name=? ORDER BY p.decided DESC,p.rowid DESC LIMIT 1""",
                          (*values, site.repo)).fetchone()

    def state(self, who):
        shown = []
        for site in SITES:
            log = self.sites.history(site.repo)
            installed = next((subject.removeprefix("Pasang ") for _, subject in log if subject.startswith("Pasang ")), None)
            with who.read() as db:
                ready = self.approved(db, who, site)
            tag = self.sites.tag(site)
            shown.append({
                "id": site.id, "name": site.name, "note": site.note, "url": self.sites.url(site), "running": self.sites.running(site),
                "snippet": tag.read_text(encoding="utf-8") if tag.is_file() else "", "repo": site.repo, "file": site.file,
                "commit": log[0][0], "installed": installed,
                "approved": ready["id"] if ready and all(subject != "Pasang " + ready["id"] for _, subject in log) else None})
        return {"model": "down" if self.ctx.models.down else "up", "sites": shown}

    def act(self, who, body):
        site = next(site for site in SITES if site.id == body.site)
        if body.action in ("model_down", "model_up"):
            self.ctx.models.down = body.action == "model_down"
        elif body.action == "snippet":
            tag = read_tag(body.html, self.ctx.settings.intake_origin)
            self.sites.tag(site).write_text(tag, encoding="utf-8", newline="")
        elif body.action == "change_code":
            self.sites.change(site)
        else:
            with who.read() as db:
                ready = self.approved(db, who, site)
            if ready is None:
                raise KitError("Belum ada usulan yang disetujui untuk kode situs ini.")
            if any(subject == "Pasang " + ready["id"] for _, subject in self.sites.history(site.repo)):
                raise KitError("Usulan yang disetujui sudah terpasang di situs ini.")
            self.sites.install(site, ready["id"], ready["diff"])

    def router(self):
        router = APIRouter(prefix="/api/kit", route_class=route_class(self.ctx.settings))
        gate = Gate.build(self.ctx)

        @router.get("/state")
        def state(who: gate.coder):
            return self.state(who)

        @router.post("/action")
        def action(body: Action, who: gate.coder):
            try:
                self.act(who, body)
            except KitError as error:
                raise Refused(409, str(error), "kit") from None
            return self.state(who)

        return router
