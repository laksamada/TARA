"""From evidence to a proposal or a handoff. No database here, so the evaluation command runs the same steps."""
import json
import re
from dataclasses import dataclass, field

from tara.ai.base import CUT, LIMITS
from tara.ai.models import ModelError
from tara.core.db import pack
from tara.core.text import secrets_in, tidy
from tara.repo import edits, policy, search

from .prompts import DIAGNOSE, SELECT, Diagnosis, Selection

STAGES = ("Membaca daftar berkas", "Mencari bagian terkait", "Memeriksa kode", "Menyusun usulan", "Memvalidasi usulan")
PICKS = 8
READ_BYTES = 90 * 1024
WHOLE = 48 * 1024           # Longer files are read around the interesting lines.
AROUND = 60
LISTED = 500
FRAMING = 4000              # Request settings around the prompts, the schema and the data.
RETRY = 24 * 1024           # Room kept free for one round of refused edits.
WITHHELD = {"secret": "tampak berisi kata sandi atau kunci", "dump": "tampak berisi hasil ekspor database",
            "long": "berisi baris yang sangat panjang",
            "unreadable": "bukan teks yang bisa dibaca atau terlalu besar", "full": "tidak muat dalam batas bacaan"}


class Halt(Exception):
    """The work may not go on. The message is shown to staff."""


class Late(Halt):
    """The time for one analysis is used up."""


@dataclass
class Result:
    """patch is None for a handoff. Then `summary` says why there is no change to review."""
    summary: str
    files_read: list
    citations: list
    checked: list
    verdict: str
    reason: str = ""
    confidence: str = "low"
    tests: list = field(default_factory=list)
    skipped: list = field(default_factory=list)     # (path, reason in words)
    patch: edits.Patch | None = None
    blobs: dict = field(default_factory=dict)
    commit: str = ""
    branch: str = ""
    reply: object = None        # the last model reply, for its model and processor names


def _size(data):
    # The data travels as JSON text inside a JSON request, so quotes and backslashes are escaped twice.
    return len(json.dumps(pack(data), ensure_ascii=False).encode())


def _room(task, system, schema, spare=0):
    return LIMITS[task].input_bytes - FRAMING - spare - len(json.dumps([system, schema.model_json_schema()]).encode())


def _say(text, size):
    """Model text for staff: no hidden characters, no secrets, a bounded length."""
    text = tidy(text)
    if secrets_in(text):
        return "Bagian ini disembunyikan karena tampak berisi kata sandi atau kunci."
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def excerpt(text, focus, budget):
    """Parts of a long file around the interesting lines, in file order, within a byte budget."""
    source = text.split("\n")
    keep, used = set(), 0
    for number in [*focus, 1]:
        span = [n for n in range(max(1, number - AROUND), min(len(source), number + AROUND) + 1) if n not in keep]
        cost = sum(len(source[n - 1].encode()) + 1 for n in span)
        if used + cost > budget:
            continue
        keep.update(span)
        used += cost
    parts = []
    for n in sorted(keep):
        if parts and parts[-1]["first_line"] + len(parts[-1]["text"]) == n:
            parts[-1]["text"].append(source[n - 1])
        else:
            parts.append({"first_line": n, "text": [source[n - 1]]})
    return [{**part, "text": "\n".join(part["text"])} for part in parts]


def supply(snapshot, paths, found, room):
    """Read the chosen files. Returns (files for the model, full texts, skipped with a reason)."""
    texts, files, skipped, left = snapshot.texts(paths), [], [], READ_BYTES
    for path in paths:
        if path not in texts:
            skipped.append((path, "unreadable"))
            continue
        problem = policy.withheld(path, texts[path])
        if problem:
            skipped.append((path, problem))
            continue
        seen = edits.view(texts[path])
        size = len(seen.encode())
        entry = {"path": path, "text": seen}
        if size > min(WHOLE, left):
            entry = {"path": path, "lines": seen.count("\n") + 1, "parts": excerpt(seen, found.lines.get(path, []), min(WHOLE // 2, left))}
            size = sum(len(p["text"].encode()) for p in entry["parts"])
        if not size and seen or _size([*files, entry]) > room:
            skipped.append((path, "full"))
            continue
        files.append(entry)
        left -= size
    return files, {f["path"]: texts[f["path"]] for f in files}, skipped


def _shown(entry, line):
    """Whether the model was given this line."""
    return "text" in entry or any(p["first_line"] <= line <= p["first_line"] + p["text"].count("\n") for p in entry["parts"])


def cite(evidence, files, texts, claims):
    """Keep only citations that match a real line and a supplied signal. The stored text comes from the file."""
    entries, kept = {f["path"]: f for f in files}, {}
    for claim in claims:
        label = evidence.label(claim.signal)
        quote = " ".join(claim.snippet.split())
        if label is None or claim.path not in texts or "\n" in claim.snippet.strip() or not re.search(r"\w{2}", quote):
            continue
        source = [" ".join(line.split()) for line in edits.view(texts[claim.path]).split("\n")]
        same = [n for n, line in enumerate(source, 1) if line == quote]
        if not same and len(quote) >= 12:
            same = [n for n, line in enumerate(source, 1) if quote in line]
        # Models count lines badly. A line that occurs once is certain without the number.
        line = claim.line if claim.line in same else same[0] if len(same) == 1 else None
        if line is None or not _shown(entries[claim.path], line):
            continue
        real = edits.view(texts[claim.path]).split("\n")[line - 1]
        kept.setdefault((claim.path, line, claim.signal),
                        {"path": claim.path, "line": line, "signal": label, "snippet": real.strip()[:300]})
    return list(kept.values())[:6]


def _summary(diagnosis, lead):
    parts = [lead, _say(diagnosis.summary, 1200), _say(diagnosis.reason, 2400)]
    return "\n\n".join(dict.fromkeys(filter(None, parts)))


LEADS = {
    "cause": "Penyebabnya mungkin sudah terlihat, tetapi Tara tidak punya perubahan yang bisa diusulkan.",
    "expected": "Menurut pemeriksaan ini, kodenya memang dibuat berjalan seperti yang dilaporkan.",
    "not_found": "Penyebabnya belum ditemukan di berkas yang dibaca.",
    "cut": "Model kehabisan jatah sebelum sampai pada kesimpulan, jadi penyebabnya belum ditemukan. Ini bisa terjadi kalau "
           "penyebabnya bukan di kode, misalnya data yang salah diisi. Tambahkan petunjuk, lalu cari lagi.",
    "uncited": "Ada dugaan penyebab, tetapi tidak ada baris kode yang bisa dicocokkan dengan bukti laporan. Perubahannya tidak ditampilkan.",
    "refused": "Ada dugaan penyebab, tetapi perubahan yang disusun tidak lolos pemeriksaan. Perubahannya tidak ditampilkan.",
}


def investigate(source, evidence, ask, step):
    """ask(task, system, data, schema) returns a model Reply. step(text) shows a stage. Both may raise Halt."""
    step(STAGES[0])
    snapshot = source.snapshot()
    listed = snapshot.files()
    checked = [f"{len(listed)} nama berkas di cabang {snapshot.branch}, versi {snapshot.commit[:10]}"]
    if snapshot.output:
        checked.append(f"{snapshot.output} berkas tidak dilihat karena foldernya biasanya berisi hasil build atau kode pihak lain")

    def done(verdict, summary, *, files=(), citations=(), skipped=(), **extra):
        return Result(summary, list(files), list(citations), checked + [f"{p} tidak dibaca karena {WITHHELD[why]}" for p, why in skipped],
                      verdict, skipped=[(p, WITHHELD[why]) for p, why in skipped], commit=snapshot.commit, branch=snapshot.branch, **extra)
    if not listed:
        return done("not_found", "Tidak ada berkas kode yang boleh dibaca di repository ini.")

    step(STAGES[1])
    found = search.rank(snapshot, evidence.clues())
    # One name or shortened line that looks like a key would stop the whole request.
    named = [p for p in found.files if not secrets_in(p, code=False)]
    if len(named) < len(found.files):
        checked.append(f"{len(found.files) - len(named)} berkas tidak dilihat karena namanya mirip kata sandi atau kunci")
    found.files = named
    found.hits = [h for h in found.hits if h["path"] in named and not policy.secrets(h["path"], h["text"])]
    repository = {"branch": snapshot.branch, "files": len(listed)}
    data = {"evidence": evidence.data(), "repository": repository, "files": found.files[:LISTED], "hits": found.hits}
    room = _room("select", SELECT, Selection)
    for name in ("files", "hits"):
        # File names matter less than the matching lines, but some of both must stay.
        while len(data[name]) > 20 and _size(data) > room:
            data[name] = data[name][:len(data[name]) * 3 // 4]
    checked += ["Bukti: " + evidence.label(item["id"]) for item in evidence.items[:6]]
    if found.hits:
        checked.append(f"{len({h['path'] for h in found.hits})} berkas dengan baris yang cocok dengan bukti")
    reply = ask("select", SELECT, data, Selection)
    known = set(found.files)
    paths = [p for p in dict.fromkeys(reply.value.paths) if p in known][:PICKS]
    if not paths:
        paths = [p for p in found.files[:5] if found.scores.get(p, 0) > 0]
    if not paths:
        return done("not_found", "Tidak ada berkas yang terkait dengan bukti laporan. Tambahkan traceback atau petunjuk, lalu cari lagi.",
                    reply=reply)

    step(STAGES[2])
    data = {"evidence": evidence.data(), "repository": repository, "files": [], "not_supplied": [], "previous_attempt": None}
    files, texts, skipped = supply(snapshot, paths, found, _room("diagnosis", DIAGNOSE, Diagnosis, RETRY) - _size(data))
    if not files:
        return done("not_found", "Berkas yang terkait tidak bisa dikirim ke model, jadi penyebabnya belum diperiksa.",
                    skipped=skipped, reply=reply)
    data |= {"files": files, "not_supplied": [{"path": p, "reason": why} for p, why in skipped]}

    names = [f["path"] + (" (sebagian)" if "parts" in f else "") for f in files]
    step(STAGES[3])
    try:
        reply = ask("diagnosis", DIAGNOSE, data, Diagnosis)
    except ModelError as error:
        if error.detail != CUT:
            raise
        return done("not_found", LEADS["cut"], files=names, skipped=skipped, reply=reply)
    step(STAGES[4])

    def judge(answer):
        """Return a Result, or raise EditError when the edits themselves are wrong."""
        cited = cite(evidence, files, texts, answer.citations)
        common = {"files": names, "citations": cited, "skipped": skipped, "reply": reply, "confidence": answer.confidence}
        if answer.verdict != "fix":
            return done(answer.verdict, _summary(answer, LEADS[answer.verdict]), **common)
        if not cited:
            return done("fix", _summary(answer, LEADS["uncited"]), **common)
        patch = edits.build(texts, [e.model_dump() for e in answer.edits])
        return done("fix", _say(answer.summary, 1200) or "Model tidak menuliskan ringkasan.", **common, reason=_say(answer.reason, 2400),
                    tests=[t for t in (_say(test, 400) for test in answer.tests[:8]) if t],
                    patch=patch, blobs={path: snapshot.blobs[path] for path in patch.texts})
    try:
        return judge(reply.value)
    except edits.EditError as error:
        refused, first = error, reply
    attempt = [e.model_dump() for e in first.value.edits]
    if _size(attempt) > RETRY - 2000:
        attempt = None      # Too large to repeat. The reason alone still helps.
    try:
        step(STAGES[3])
        reply = ask("diagnosis", DIAGNOSE, data | {"previous_attempt": {"edits": attempt, "refused_because": refused.hint}}, Diagnosis)
        step(STAGES[4])
        return judge(reply.value)
    except edits.EditError as error:
        refused = error
    except ModelError as error:
        if error.code in ("off", "stopped"):
            raise
        reply = first       # The first diagnosis is still worth handing over.
    except Late:
        reply = first
    checked.append("Perubahan dari model ditolak: " + refused.text)
    return done("fix", _summary(reply.value, LEADS["refused"]), files=names, citations=cite(evidence, files, texts, reply.value.citations),
                skipped=skipped, confidence=reply.value.confidence, reply=reply)
