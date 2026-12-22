"""Connecting a repository. Only an installation proven with the user's own GitHub code is accepted."""
import json
import logging
import re
from typing import Annotated

from fastapi import Query
from fastapi.responses import RedirectResponse
from pydantic import AfterValidator

from tara.core import flow
from tara.core.db import pack
from tara.core.web import Input, Refused, digest, token

from . import views
from .forms import refuse
from .proposals import drop_repo_work

LOG = logging.getLogger("tara")
LINK = 15 * 60


def _branch(value):
    value = value.strip()
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./+#-]{0,199}", value) or ".." in value or "//" in value
            or value.endswith(("/", ".", ".lock"))):
        refuse("Nama cabang tidak sesuai.")
    return value


Branch = Annotated[str, AfterValidator(_branch)]


class Local(Input):
    path: str
    branch: Branch


class Select(Input):
    repo_id: int
    branch: Branch


def local_name(root, path, branch):
    """Return the folder relative to the allowed root, after links are resolved."""
    if root is None:
        raise Refused(409, "Server ini belum mengizinkan repository lokal.", "local_off")
    wrong = Refused(422, "Folder repository tidak ditemukan di tempat yang diizinkan server.", "path")
    try:
        root = root.resolve()
        folder = (root / path.strip()).resolve()
        if not path.strip() or folder == root or not folder.is_relative_to(root) or not (folder / ".git").is_dir():
            raise wrong
        git = folder / ".git"
        packed = (git / "packed-refs").read_text("utf-8", "replace") if (git / "packed-refs").is_file() else ""
        known = ((git / "refs" / "heads" / branch).is_file() or (git / "reftable").is_dir()
                 or any(line.endswith(" refs/heads/" + branch) for line in packed.splitlines()))
    except (OSError, ValueError):
        raise wrong from None
    if not known:
        raise Refused(422, "Cabang itu tidak ada di repository ini.", "branch")
    return folder.relative_to(root).as_posix()


def routes(api, ctx, gate):
    def client():
        if not ctx.settings.github_ready or ctx.github is None:
            raise Refused(409, "Server ini belum terhubung ke GitHub App.", "github_off")
        return ctx.github

    def connect(db, who, project_id, kind, name, branch, installation=None, repo=None):
        now = ctx.clock()
        drop_repo_work(db, now, project_id, who.name)
        # New code needs its own decision about who may read it.
        db.execute("UPDATE projects SET code_access='off' WHERE id=?", (project_id,))
        db.execute("""INSERT OR REPLACE INTO repos(project_id,kind,installation_id,repo_id,name,branch,connected_by,created)
                      VALUES(?,?,?,?,?,?,?,?)""", (project_id, kind, installation, repo, name, branch, who.user_id, now))
        flow.audit(db, now, who.org_id, "repo.connect", project_id, f"Repository {name} cabang {branch} dihubungkan.",
                   actor_id=who.user_id, actor=who.name)
        return views.project(ctx, db, who, who.find(db, "projects", project_id))

    def remember(db, who, project_id, value, choices=None):
        """`value` is a state on its way to GitHub. With choices, the row holds what this session proved instead."""
        db.execute("INSERT INTO github_links(digest,project_id,user_id,session_digest,expires,choices) VALUES(?,?,?,?,?,?)",
                   (digest(value), project_id, who.user_id, who.digest, ctx.clock() + LINK, choices))

    def verified(db, who, project_id):
        """The repositories this session proved access to for this project."""
        who.find(db, "projects", project_id)
        row = db.execute("""SELECT * FROM github_links WHERE project_id=? AND user_id=? AND session_digest=?
                            AND choices IS NOT NULL AND expires>?""",
                         (project_id, who.user_id, who.digest, ctx.clock())).fetchone()
        if row is None:
            raise Refused(409, "Hubungkan GitHub lagi. Izin sebelumnya sudah lewat 15 menit.", "github_link")
        return row

    @api.post("/projects/{project_id}/repo/local")
    def local(project_id: str, body: Local, who: gate.owner_now):
        with who.read() as db:
            who.find(db, "projects", project_id)
        name = local_name(ctx.settings.local_repos, body.path, body.branch)
        with who.write() as db:
            who.find(db, "projects", project_id)
            return connect(db, who, project_id, "local", name, body.branch)

    @api.post("/projects/{project_id}/repo/github")
    def github(project_id: str, who: gate.owner_now):
        state, now = token(), ctx.clock()
        with who.write() as db:
            who.find(db, "projects", project_id)
            app = client()
            db.execute("DELETE FROM github_links WHERE expires<=? OR (project_id=? AND session_digest=?)",
                       (now, project_id, who.digest))
            remember(db, who, project_id, state)
        return {"url": app.authorize_url(state)}

    @api.get("/github/callback")
    def callback(who: gate.owner, state: str = Query("", max_length=200), code: str = Query("", max_length=500),
                 installation_id: str = Query("", max_length=20), setup_action: str = Query("", max_length=20)):
        app, now = client(), ctx.clock()
        with who.write() as db:
            # Deleting first makes the state one-time, even when GitHub refuses the code below.
            row = db.execute("""DELETE FROM github_links WHERE digest=? AND user_id=? AND session_digest=? AND expires>?
                                AND choices IS NULL RETURNING project_id""",
                             (digest(state), who.user_id, who.digest, now)).fetchone()
            if row:
                who.find(db, "projects", row["project_id"])
        if row is None:
            raise Refused(403, "Tautan GitHub ini sudah dipakai atau kedaluwarsa. Mulai lagi dari halaman situs.", "state")
        # "request" means that an administrator on GitHub still has to agree to the installation.
        if not code or setup_action == "request" or not re.fullmatch(r"([1-9]\d{0,17})?", installation_id):
            raise Refused(422, "GitHub belum menyelesaikan pemasangan. Mulai lagi dari halaman situs.", "github")
        try:
            found = app.installation_repos(code, int(installation_id) if installation_id else None)
        except Exception as error:
            LOG.warning("GitHub installation was not verified (%s)", type(error).__name__)
            raise Refused(403, "GitHub tidak memastikan bahwa kamu punya akses ke pemasangan ini.", "github") from None
        with who.write() as db:
            who.find(db, "projects", row["project_id"])
            if not found and not installation_id:
                state = token()
                remember(db, who, row["project_id"], state)
                return RedirectResponse(app.install_url(state), 303)
            remember(db, who, row["project_id"], token(), pack(found))
            flow.audit(db, now, who.org_id, "repo.github", row["project_id"], "Pemasangan GitHub diperiksa.",
                       actor_id=who.user_id, actor=who.name)
        return RedirectResponse(f"{ctx.settings.hub_origin}/#/situs/{row['project_id']}/kode?pilih=1", 303)

    @api.get("/projects/{project_id}/repo/choices")
    def choices(project_id: str, who: gate.owner):
        with who.read() as db:
            return {"repos": [{key: repo[key] for key in ("id", "name", "branch")}
                              for repo in json.loads(verified(db, who, project_id)["choices"])]}

    @api.post("/projects/{project_id}/repo/select")
    def select(project_id: str, body: Select, who: gate.owner_now):
        with who.read() as db:
            row = verified(db, who, project_id)
        chosen = next((r for r in json.loads(row["choices"]) if r["id"] == body.repo_id), None)
        if chosen is None:
            raise Refused(404, "Repository itu tidak ada di pemasangan GitHub ini.", "missing")
        if body.branch != chosen["branch"]:
            try:
                # Only the default branch is known to exist. Asking for no files still resolves the branch.
                client().source(chosen["installation"], body.repo_id, body.branch).blobs([])
            except Refused:
                raise
            except Exception as error:
                LOG.warning("GitHub branch was not confirmed (%s)", type(error).__name__)
                raise Refused(422, "Cabang itu tidak bisa dibuka di GitHub.", "branch") from None
        with who.write() as db:
            row = verified(db, who, project_id)
            db.execute("DELETE FROM github_links WHERE digest=?", (row["digest"],))
            return connect(db, who, project_id, "github", chosen["name"], body.branch, chosen["installation"], body.repo_id)

    @api.delete("/projects/{project_id}/repo")
    def disconnect(project_id: str, who: gate.owner):
        now = ctx.clock()
        with who.write() as db:
            who.find(db, "projects", project_id)
            if db.execute("DELETE FROM repos WHERE project_id=?", (project_id,)).rowcount:
                drop_repo_work(db, now, project_id, who.name)
                flow.audit(db, now, who.org_id, "repo.disconnect", project_id, "Repository dilepas. Akses kode dimatikan.",
                           actor_id=who.user_id, actor=who.name)
            db.execute("UPDATE projects SET code_access='off' WHERE id=?", (project_id,))
            db.execute("DELETE FROM github_links WHERE project_id=?", (project_id,))
            return views.project(ctx, db, who, who.find(db, "projects", project_id))
