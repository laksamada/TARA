"""Short messages to one Slack or Discord channel. Delivery is best effort and never blocks a report."""
import logging
import re
from urllib.parse import urlsplit

import httpx

from tara.core import flow

LOG = logging.getLogger("tara")
# httpx logs full request addresses at INFO, and a webhook address is a secret.
logging.getLogger("httpx").setLevel(logging.WARNING)
ALLOWED = re.compile(r"https://(?:hooks\.slack\.com/services/[A-Za-z0-9/_-]{10,200}"
                     r"|discord\.com/api/webhooks/\d{5,30}/[A-Za-z0-9_-]{10,200})")
TRANSPORT = None    # Replaced in tests.
TEXT = {"it": "menunggu diperiksa petugas", "code": "perlu perbaikan kode", "fixing": "masih bermasalah menurut pelapor"}
REPLY = "menunggu balasan petugas"


def allowed(url):
    return ALLOWED.fullmatch(url) is not None


def send(ctx, project_id, text):
    """Return True when the channel accepted the message."""
    with ctx.db.read() as db:
        row = db.execute("SELECT alert_url FROM projects WHERE id=?", (project_id,)).fetchone()
    url = row and row["alert_url"]
    if not url or not allowed(url):
        return False
    if urlsplit(url).hostname == "discord.com":
        payload = {"content": text[:1900], "allowed_mentions": {"parse": []}}
    else:
        payload = {"text": text[:1900].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")}
    try:
        with httpx.Client(timeout=5, follow_redirects=False, trust_env=False, transport=TRANSPORT) as client:
            status = client.post(url, json=payload).status_code
    except Exception as error:
        LOG.warning("Alert for %s was not delivered (%s)", project_id, type(error).__name__)
        return False
    if not 200 <= status < 300:
        LOG.warning("Alert for %s was refused (%s)", project_id, status)
        return False
    return True


# One message per ticket, and another one only after its own reporter brought it back.
WAITING = f"""FROM tickets t JOIN projects p ON p.id=t.project_id WHERE (t.status IN ('it','code') OR {flow.REPLIED}
        OR t.status='fixing' AND EXISTS (SELECT 1 FROM events e WHERE e.ticket_id=t.id AND e.kind='still_broken'))
    AND NOT EXISTS (SELECT 1 FROM events e WHERE e.ticket_id=t.id AND e.kind='alerted' AND e.id>coalesce(
        (SELECT max(b.id) FROM events b WHERE b.ticket_id=t.id AND b.kind IN ('still_broken','returned')),0))"""


def _mark(db, now, row):
    flow.event(db, now, row["org_id"], "alerted", "", ticket=row["id"])


def skip_existing(db, now, project_id):
    """Turning alerts on announces new reports only, not the backlog."""
    for row in db.execute("SELECT t.id,t.org_id " + WAITING + " AND p.id=?", (project_id,)).fetchall():
        _mark(db, now, row)


def pending(ctx):
    """Worker task: announce one ticket. Returns True when there may be more."""
    query = "SELECT t.id,t.org_id,t.project_id,t.status,p.name " + WAITING + """
        AND p.alert_url IS NOT NULL ORDER BY t.updated,t.id LIMIT 1"""
    with ctx.db.read() as db:
        if not db.execute(query).fetchone():
            return False
    with ctx.db.write() as db:
        row = db.execute(query).fetchone()
        if row is None:
            return False
        # Marked before sending: a crash loses one message instead of repeating it.
        _mark(db, ctx.clock(), row)
    send(ctx, row["project_id"], f"{row['name']}: laporan {row['id']} {TEXT.get(row['status'], REPLY)}. "
                                 f"{ctx.settings.hub_origin}/#/tiket/{row['id']}")
    return True
