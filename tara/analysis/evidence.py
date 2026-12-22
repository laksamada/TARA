"""What was observed about a problem, as numbered items that a diagnosis can point at."""
import json
from dataclasses import dataclass, field

from tara.core.text import mask
from tara.repo import search

TICKETS, MESSAGES, ERRORS, REQUESTS, PAGES, EARLIER = 8, 5, 5, 8, 3, 3
TRACE_HEAD, TRACE_TAIL = 4000, 8000
QUIET = {401, 403, 404, 409, 422, 429}      # Refusals that sites give on purpose.


@dataclass
class Evidence:
    """items: dicts with an id. Pages are context only, so a citation cannot lean on them."""
    items: list = field(default_factory=list)
    pages: list = field(default_factory=list)
    note: str = ""      # what the developer who started the search added
    earlier: list = field(default_factory=list)     # proposals that people sent back, newest first

    def data(self):
        return {"items": self.items, "pages": self.pages, "developer_note": self.note or None,
                "earlier_proposals": self.earlier}

    def label(self, key):
        """The item in words for people, or None when no such item was supplied."""
        item = next((i for i in self.items if i["id"] == key), None)
        if item is None:
            return None
        if item["kind"] == "request":
            return f"{item['method']} {item['path']} {item['status'] or 'tanpa jawaban'}"
        if item["kind"] == "traceback":
            lines = [line.strip() for line in item["text"].split("\n") if line.strip()]
            python = lines[0].startswith("Traceback (")
            return "Traceback: " + (lines[-1] if python else lines[0])[:160]
        return ("Laporan: " if item["kind"] == "message" else "") + " ".join(item["text"].split())[:160]

    def clues(self):
        kind = lambda name: [i for i in self.items if i["kind"] == name]
        return search.clues(
            # Only the first words count, and a developer knows more about the code than a reporter does.
            messages=[self.note, *(e["sent_back_because"] for e in self.earlier[:1]), *(i["text"] for i in kind("message"))], pages=self.pages,
            errors=[(i["text"], i["stack"]) for i in kind("error")],
            requests=[(i["method"], i["path"]) for i in kind("request")],
            traceback="\n".join(i["text"] for i in kind("traceback")))


def _shorten(text):
    if len(text) <= TRACE_HEAD + TRACE_TAIL:
        return text
    return text[:TRACE_HEAD] + "\n[bagian tengah dipotong]\n" + text[-TRACE_TAIL:]


def gather(reports, traceback=None, note=""):
    """reports: (message, follow-up answer or None, signals), newest first. Repeats are counted, not repeated.

    Masked again: a text that was shortened later, or stored under older rules, could stop the whole request.
    """
    again = lambda text: mask(text)[0]
    messages, errors, requests, pages = {}, {}, {}, {}
    for message, answer, signals in reports:
        text = message + (f"\nJawaban susulan: {answer}" if answer else "")
        messages[again(text)] = messages.get(again(text), 0) + 1
        for e in signals.get("errors") or []:
            errors.setdefault((e["message"], (e.get("stack") or "").split("\n")[-1][:200]), e)
        for r in signals.get("requests") or []:
            requests[(r["method"], r["path"], r["status"])] = r
        if signals.get("page"):
            pages[signals["page"]] = True
    items = [{"id": f"error-{n}", "kind": "error", "text": again(e["message"]), "stack": again(e.get("stack") or "") or None}
             for n, e in enumerate(list(errors.values())[:ERRORS], 1)]
    # Server failures first. A missing icon must not push them out.
    telling = sorted(requests, key=lambda r: (r[2] in QUIET, r[2] < 500))[:REQUESTS]
    items += [{"id": f"request-{n}", "kind": "request", "method": m, "path": p, "status": s}
              for n, (m, p, s) in enumerate(telling, 1)]
    if traceback and traceback.strip():
        items.append({"id": "traceback", "kind": "traceback", "text": _shorten(traceback.strip())})
    items += [{"id": f"message-{n}", "kind": "message", "text": text} for n, text in enumerate(list(messages)[:MESSAGES], 1)]
    return Evidence(items, list(pages)[:PAGES], note.strip())


def _sent_back(db, problem):
    """What people already turned down for this problem, only from the repository that is connected now."""
    rows = db.execute("""SELECT r.state,r.summary,r.files,r.decision_reason FROM proposals r JOIN repos c ON c.project_id=r.project_id
        WHERE r.problem_id=? AND r.org_id=? AND r.created>=c.created AND r.decision_reason IS NOT NULL
        AND (r.state='rejected' OR r.state='stale' AND r.decided_by<>'Tara') ORDER BY r.decided DESC,r.rowid DESC LIMIT ?""",
                      (problem["id"], problem["org_id"], EARLIER)).fetchall()
    return [{"outcome": "rejected" if r["state"] == "rejected" else "approved_then_sent_back", "summary": mask(r["summary"][:600])[0],
             "files": [f["path"] for f in json.loads(r["files"])], "sent_back_because": mask(r["decision_reason"])[0]} for r in rows]


def load(db, problem, note=""):
    """Read the newest reports of one problem. The caller already checked organisation and project."""
    rows = db.execute("""SELECT t.message,t.question_answer,s.data FROM tickets t LEFT JOIN signals s ON s.ticket_id=t.id
        WHERE t.problem_id=? AND t.org_id=? AND t.project_id=? ORDER BY t.created DESC,t.id DESC LIMIT ?""",
                      (problem["id"], problem["org_id"], problem["project_id"], TICKETS)).fetchall()
    seen = gather([(r["message"], r["question_answer"], json.loads(r["data"]) if r["data"] else {}) for r in rows],
                  problem["traceback"], note)
    seen.earlier = _sent_back(db, problem)
    return seen
