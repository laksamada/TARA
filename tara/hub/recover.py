"""Make a password reset link on the server, for an owner whom nobody in the hub can help:

python -m tara.hub.recover EMAIL

Prints one link that works once within 24 hours. Older reset links of that account stop working.
"""
import argparse
import sys
import time

from tara.core import flow
from tara.core.db import Database
from tara.core.settings import Settings
from tara.core.web import digest, token

from .team import RESET


def main(argv=None, *, settings=None, clock=time.time, out=print):
    parser = argparse.ArgumentParser(prog="python -m tara.hub.recover", description="Make a password reset link for one account.")
    parser.add_argument("email")
    email = parser.parse_args(argv).email.strip().lower()
    settings = settings or Settings.load()
    if not settings.database.is_file():
        out(f"There is no Tara database in {settings.data}. Check TARA_DATA_DIR.")
        return 1
    code, now = token(), clock()
    with Database(settings.database).write() as db:
        user = db.execute("SELECT id,name FROM users WHERE email=?", (email,)).fetchone()
        if user is None:
            out("No account uses that email.")
            return 1
        orgs = db.execute("SELECT org_id FROM memberships WHERE user_id=?", (user["id"],)).fetchall()
        # The reset route accepts only an account that belongs to one organisation.
        if len(orgs) != 1:
            out("That account belongs to no organisation. An owner can send a new invitation, which also sets a new password." if not orgs
                else "That account belongs to several organisations, so a reset link does not work for it. No link was made.")
            return 1
        db.execute("DELETE FROM resets WHERE user_id=?", (user["id"],))
        db.execute("INSERT INTO resets(digest,user_id,created_by,expires) VALUES(?,?,'server',?)",
                   (digest(code), user["id"], now + RESET))
        flow.audit(db, now, orgs[0]["org_id"], "member.reset", user["id"],
                   f"Tautan atur ulang kata sandi untuk {user['name']} dibuat di server.", actor="Pengelola server")
    out(f"{settings.hub_origin}/#/sandi/{code}")
    out("This link works once within 24 hours. Give it only to the owner of the account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
