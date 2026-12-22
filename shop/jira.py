"""Jira Cloud delivery for server-authored Sela incident reports."""

import hashlib
import json
import re
import sqlite3
import time
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

import httpx


SITE = re.compile(r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.atlassian\.net/?")
CLOUD = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
INCIDENT = re.compile(r"[0-9a-f]{32}")
SENSITIVE = re.compile(
    r"@|https?:|www\.|[a-z]\.[a-z]{2,}\b|(?:\d[ .()-]*){7}|[a-z0-9_-]{28,}"
    r"|\b(?:password|kata sandi|cookie|bearer|token|authorization|alamat|penerima|telepon|email|otp"
    r"|api[ _-]?key|private[ _-]?key|cvv|nomor kartu|pin|secret)\b|\bsk[-_]|\bSL-[0-9a-f]{10}\b",
    re.I,
)


def safe_line(text, limit):
    if not isinstance(text, str) or not 0 < len(text) <= limit or text.strip() != text:
        return False
    return re.fullmatch(r"""[\w .,'’“”"():|!?-]+""", text) is not None and not SENSITIVE.search(text)


def safe_report(incident, summary, steps):
    return (isinstance(incident, str) and INCIDENT.fullmatch(incident) is not None
            and safe_line(summary, 180) and isinstance(steps, list) and 1 <= len(steps) <= 12
            and all(safe_line(line, 400) for line in steps))


def label(incident_id):
    return "tara-" + hashlib.sha256(incident_id.encode()).hexdigest()[:32]


def category(issue):
    status = issue.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key")
    if status == "completed":
        return "done"
    if status == "in-flight":
        return "indeterminate"
    return status if status in ("new", "indeterminate", "done") else None


class JiraError(Exception):
    def __init__(self, reason, *, retry=False, wait=0, uncertain=False):
        super().__init__(reason)
        self.reason = reason
        self.retry = retry
        self.wait = wait
        self.uncertain = uncertain


class Jira:
    @classmethod
    def from_env(cls, env: Mapping[str, str], db: Path, *, transport=None, clock=time.time):
        jira = cls()
        jira.db = Path(db)
        jira.clock = clock
        jira.transport = transport
        jira.configured = False
        jira.scope = None
        jira.problem = "storage"
        try:
            jira.db.parent.mkdir(parents=True, exist_ok=True)
            with closing(jira._connect()) as conn, conn:
                if conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    return jira
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS jira_outbox (
                        incident TEXT PRIMARY KEY, scope TEXT, payload TEXT NOT NULL,
                        state TEXT NOT NULL, issue_key TEXT, category TEXT, reason TEXT,
                        due REAL NOT NULL, attempt INTEGER DEFAULT 0, revision INTEGER DEFAULT 0,
                        UNIQUE(scope, issue_key)
                    );
                    CREATE INDEX IF NOT EXISTS jira_due ON jira_outbox(due);
                    CREATE TABLE IF NOT EXISTS jira_throttle (scope TEXT PRIMARY KEY, until REAL);
                """)
        except (OSError, sqlite3.Error):
            return jira

        def value(name):
            raw = env.get("JIRA_" + name, "")
            return raw if isinstance(raw, str) else "\x00"

        site, cloud = value("BASE_URL"), value("CLOUD_ID")
        project, kind = value("PROJECT_KEY"), value("ISSUE_TYPE") or "Bug"
        email, token = value("EMAIL"), value("API_TOKEN")
        jira.problem = "configuration" if any((site, cloud, project, email, token)) else "disabled"
        if not (SITE.fullmatch(site) and (not cloud or CLOUD.fullmatch(cloud))
                and re.fullmatch(r"[A-Z][A-Z0-9_]{1,31}", project)):
            return jira
        jira.site = site.rstrip("/")
        if not (re.fullmatch(r"[\w][\w .()-]{0,62}", kind) and kind == kind.strip()
                and len(email) <= 254 and re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", email)
                and re.fullmatch(r"[!-~]{1,4096}", token)):
            return jira
        jira.cloud, jira.project, jira.kind = cloud, project, kind
        jira.auth = httpx.BasicAuth(email, token)
        account = hashlib.sha256(email.lower().encode()).hexdigest()
        jira.scope = f"{jira.site}|{cloud}|{project}|{account}"
        host = f"https://api.atlassian.com/ex/jira/{cloud}" if cloud else jira.site
        jira.base = host + "/rest/api/3"
        jira.configured = True
        jira.problem = None
        return jira

    def _connect(self):
        conn = sqlite3.connect(self.db, timeout=2)
        conn.row_factory = sqlite3.Row
        return conn

    def enqueue(self, incident_id: str, summary: str, steps: list[str]) -> bool:
        """Accept technical reports from the service or its private operator, never a customer transcript."""
        if not safe_report(incident_id, summary, steps):
            return False
        payload = json.dumps([summary, steps], ensure_ascii=False)
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute("""INSERT INTO jira_outbox(incident,scope,payload,state,due,reason)
                                VALUES (?,?,?,'pending',?,?) ON CONFLICT(incident) DO NOTHING""",
                             (incident_id, self.scope, payload, self.clock(), None if self.scope else "unbound"))
                row = conn.execute("SELECT scope FROM jira_outbox WHERE incident=?", (incident_id,)).fetchone()
                return row["scope"] in (self.scope, None)
        except sqlite3.Error:
            return False

    def _valid_key(self, key):
        return (self.configured and isinstance(key, str)
                and re.fullmatch(self.project + r"-[1-9][0-9]{0,17}", key) is not None)

    def status(self, incident_id: str) -> dict:
        unavailable = {"state": "failed", "key": None, "status_category": None}
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("""SELECT state,issue_key,category,scope FROM jira_outbox
                                      WHERE incident=?""", (incident_id,)).fetchone()
        except sqlite3.Error:
            return unavailable
        if not row or row["scope"] not in (self.scope, None):
            return unavailable
        if row["state"] == "sent" and self._valid_key(row["issue_key"]):
            status = row["category"] if row["category"] in ("new", "indeterminate", "done") else None
            return {"state": "sent", "key": row["issue_key"], "status_category": status}
        if row["state"] in ("pending", "unknown"):
            return {"state": row["state"], "key": None, "status_category": None}
        return unavailable

    def accept_unbound(self, incident_id: str, *, site: str, project: str, cloud_id: str = "") -> bool:
        """Bind one offline report only when an operator names this exact destination."""
        if not self.configured or (site, project, cloud_id) != (self.site, self.project, self.cloud):
            return False
        try:
            with closing(self._connect()) as conn, conn:
                changed = conn.execute("""UPDATE jira_outbox SET scope=?,due=?,reason=NULL
                                          WHERE incident=? AND scope IS NULL AND state='pending'""",
                                       (self.scope, self.clock(), incident_id))
                return changed.rowcount == 1
        except sqlite3.Error:
            return False

    def retry_failed(self, incident_id: str) -> bool:
        """Local operator action, only after correcting a confirmed failure."""
        if not self.configured:
            return False
        try:
            with closing(self._connect()) as conn, conn:
                changed = conn.execute("""UPDATE jira_outbox SET state='pending',due=?,attempt=0,reason=NULL
                                          WHERE incident=? AND scope=? AND state='failed' AND issue_key IS NULL
                                          AND reason IN ('post_400','post_401','post_403','post_404','post_422')""",
                                       (self.clock(), incident_id, self.scope))
                return changed.rowcount == 1
        except sqlite3.Error:
            return False

    def _request(self, path, params=None, *, body=None, tenant=False):
        url = self.site + "/_edge/tenant_info" if tenant else self.base + path
        posting = body is not None
        try:
            with httpx.Client(transport=self.transport, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(10, connect=5)) as client:
                with client.stream("POST" if posting else "GET", url, params=params, json=body,
                                   auth=None if tenant else self.auth,
                                   headers={"Accept": "application/json", "Accept-Encoding": "identity"}) as r:
                    code = r.status_code
                    if code != (201 if posting else 200):
                        seconds = r.headers.get("Retry-After", "")
                        wait = int(seconds) if re.fullmatch(r"[0-9]{1,9}", seconds) else 0
                        reason = {401: "authentication", 403: "permission", 404: "not_found",
                                  429: "rate_limit"}.get(code, "rejected" if code < 500 else "unavailable")
                        rejected = posting and code in (400, 401, 403, 404, 422)
                        if rejected:
                            reason = f"post_{code}"
                        raise JiraError(reason, retry=not posting and (code in (408, 429) or code >= 500),
                                        wait=wait, uncertain=posting and not rejected)
                    raw = bytearray()
                    for chunk in r.iter_bytes():
                        if len(raw) + len(chunk) > 256 * 1024:
                            raise JiraError("invalid_response", uncertain=posting)
                        raw.extend(chunk)
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise JiraError("invalid_response", uncertain=posting)
            return result
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise JiraError("connection", retry=True) from None
        except (httpx.HTTPError, ValueError, RecursionError):
            raise JiraError("invalid_response", retry=not posting, uncertain=posting) from None

    def _check(self):
        if self.cloud and self._request("", tenant=True).get("cloudId") != self.cloud:
            raise JiraError("site_mismatch")
        required = ("BROWSE_PROJECTS", "CREATE_ISSUES")
        data = self._request("/mypermissions", {"projectKey": self.project, "permissions": ",".join(required)})
        permissions = data.get("permissions", {})
        if not all(permissions.get(name, {}).get("havePermission") is True for name in required):
            raise JiraError("permission")
        meta = self._request(f"/issue/createmeta/{self.project}/issuetypes", {"maxResults": 100})
        types = meta.get("issueTypes", meta.get("values", []))
        matches = [item.get("id") for item in types
                   if item.get("name") == self.kind and item.get("subtask") is False]
        if len(matches) != 1 or not isinstance(matches[0], str) or not re.fullmatch("[0-9]{1,20}", matches[0]):
            raise JiraError("issue_type")
        return matches[0]

    def preflight(self) -> dict:
        if not self.configured:
            return {"ok": False, "reason": self.problem}
        try:
            self._check()
            return {"ok": True, "reason": "ready"}
        except JiraError as error:
            return {"ok": False, "reason": error.reason}
        except (TypeError, AttributeError):
            return {"ok": False, "reason": "invalid_response"}

    def _claim(self):
        now = self.clock()
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM jira_throttle WHERE scope=? AND until>?", (self.scope, now)).fetchone():
                return None
            row = conn.execute("""SELECT * FROM jira_outbox WHERE scope=?
                                  AND state!='failed' AND due<=? ORDER BY due,rowid LIMIT 1""",
                               (self.scope, now)).fetchone()
            if row:
                conn.execute("""UPDATE jira_outbox SET due=?, revision=revision+1
                                WHERE incident=?""", (now + 120, row["incident"]))
            return row

    def _create(self, row):
        summary, steps = json.loads(row["payload"])
        if not safe_report(row["incident"], summary, steps):
            raise JiraError("invalid_template")
        type_id = self._check()
        description = {"type": "doc", "version": 1, "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": step}]} for step in steps
        ]}
        fields = {"project": {"key": self.project}, "issuetype": {"id": type_id}, "summary": summary,
                  "labels": [label(row["incident"])], "description": description}
        # After a crash, no worker can tell whether Jira received this POST.
        with closing(self._connect()) as conn, conn:
            if not conn.execute("""UPDATE jira_outbox SET state='unknown',due=?
                                   WHERE incident=? AND revision=? AND state='pending'""",
                                (self.clock() + 120, row["incident"], row["revision"] + 1)).rowcount:
                raise JiraError("lease_expired")
        return self._request("/issue", body={"fields": fields})

    def _find(self, row):
        tag = label(row["incident"])
        data = self._request("/search/jql", {
            "jql": f'project = "{self.project}" AND labels = "{tag}"',
            "fields": "labels,status", "maxResults": 2,
        })
        issues = data.get("issues")
        if (not isinstance(issues, list) or len(issues) != 1 or data.get("nextPageToken")
                or data.get("isLast", True) is not True or data.get("total", 1) != 1):
            raise JiraError("unconfirmed")
        labels = issues[0].get("fields", {}).get("labels")
        if not isinstance(labels, list) or tag not in labels:
            raise JiraError("unconfirmed")
        return issues[0]

    def process_one(self) -> bool:
        if not self.configured:
            return False
        try:
            row = self._claim()
            if row is None:
                return False
            self._process(row)
            return True
        except sqlite3.Error:
            return False

    def _process(self, row):
        state, key, previous = row["state"], row["issue_key"], row["category"]
        current, reason, wait = previous, None, 0
        attempt = min(row["attempt"] + 1, 8)
        try:
            if state == "pending":
                result = self._create(row)
                state = "unknown"
            elif state == "unknown":
                result = self._find(row)
            elif state == "sent" and self._valid_key(key):
                result = self._request(f"/issue/{key}", {"fields": "status"})
            else:
                raise JiraError("invalid_key")
            found = result.get("key")
            if not self._valid_key(found) or (key and key != found):
                raise JiraError("invalid_key")
            new_category = None if row["state"] == "pending" else category(result)
            if state == "sent" and not new_category:
                raise JiraError("invalid_status")
            if state != "sent" or previous != new_category:
                attempt = 0
            state, key, current = "sent", found, new_category
        except JiraError as error:
            reason, wait = error.reason, error.wait
            if error.uncertain:
                state = "unknown"
            elif state == "pending" and (not error.retry or attempt >= 6):
                state = "failed"
        except (AttributeError, TypeError, ValueError):
            reason = "invalid_response"
            if state == "pending":
                state = "failed"
        delay = max(wait, min(3600, 30 * 2 ** attempt))
        with closing(self._connect()) as conn, conn:
            if reason == "rate_limit":
                conn.execute("""INSERT INTO jira_throttle VALUES(?,?)
                                ON CONFLICT(scope) DO UPDATE SET until=MAX(until,excluded.until)""",
                             (self.scope, self.clock() + delay))
            conn.execute("""UPDATE jira_outbox SET state=?,issue_key=?,category=?,attempt=?,due=?,reason=?
                            WHERE incident=? AND revision=?""",
                         (state, key, current, attempt, self.clock() + delay, reason,
                          row["incident"], row["revision"] + 1))
