"""Fixed answers for local tests. They follow simple rules and are labelled, so nobody mistakes them for a model."""
import json
import os
import re
from pathlib import Path

from tara.core.settings import ROOT

from .base import Chat, ModelError
from .signature import IGNORED

SAMPLE = ROOT / "tara" / "repo" / "sample" / "answers.json"
COMMON = set("""yang untuk dengan dari pada saya kamu kami kita tidak bisa sudah belum masih juga tapi tetapi kalau karena
    atau akan agar saat waktu tadi lagi terus coba tolong mohon kenapa bagaimana gimana apakah kok dong nih mana sini
    this that with from have does what when where your please there they cannot could would should about after before
    just into then than them were will been being also only some still here""".split())
VAGUE = 5


def words(text):
    """Five-letter stems are enough to match 'keranjang' with 'keranjangnya'."""
    return {word[:5] for word in re.findall(r"[^\W\d_]{4,}", text.lower()) if word not in COMMON}


def leaves(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from leaves(item)


def triage(data):
    message = " ".join(data["message"].split())
    title = message[:80] if len(message) >= 5 else "Laporan: " + message
    answer = {"outcome": "it", "note": None, "question": None, "title": title,
              "reason": "Tidak ada bukti teknis dan tidak ada catatan yang cocok.", "same_as": None}
    said = words(message)
    for problem in data["open_problems"]:
        if len(said & words(problem["title"])) >= 3:
            answer["same_as"] = problem["id"]
            break
    if data["errors"] or any(r["status"] == 0 or r["status"] >= 400 and r["status"] not in IGNORED
                             for r in data["failed_requests"]):
        return answer | {"outcome": "code", "reason": "Browser mencatat kesalahan saat laporan dibuat."}
    scores = [(len(said & words(note["title"] + " " + note["body"])), note["id"]) for note in data["notes"]]
    score, note = max(scores, key=lambda pair: pair[0], default=(0, None))
    if score >= 3 and score * 2 >= len(said):
        return answer | {"outcome": "explain", "note": note, "reason": "Kata-kata laporan cocok dengan catatan ini."}
    if data["may_ask"] and len(message.split()) <= VAGUE:
        return answer | {"outcome": "question", "question": "what_happened",
                         "reason": "Laporannya terlalu singkat untuk diarahkan."}
    return answer


class Scripted(Chat):
    name, processor = "scripted", "Jawaban contoh, bukan model AI"
    model, answers = "scripted", frozenset({"scripted"})
    external, scripted = False, True

    def __init__(self, files=None):
        """TARA_SCRIPTS is a directory list for the test kit. Models passes it on only in kit mode."""
        self.files = [SAMPLE, *(files or [])]

    def options(self, task, limits):
        return {"task": task}

    def send(self, body, limits):
        body = json.loads(body)
        data = json.loads(body["messages"][1]["content"])
        fields = body["response_format"]["json_schema"]["schema"]["properties"]
        answer = triage(data) if body["task"] == "triage" else self.code(data, fields)
        return {"model": self.model, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost": 0}}

    def entries(self):
        found = []
        for file in self.files:
            try:
                found += json.loads(file.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (ValueError, TypeError, OSError):
                raise ModelError("unavailable", f"cannot read {file.name}") from None
        return found

    def code(self, data, fields):
        """The schema tells the two code questions apart: only the diagnosis has a verdict."""
        texts = [text.replace("\r\n", "\n") for text in leaves(data)]
        try:
            hit = next((e for e in self.entries() if any(e["find"].replace("\r\n", "\n") in t for t in texts)), None)
            if "verdict" in fields:
                return hit["diagnosis"] if hit else {name: value for name, value in {
                    "verdict": "not_found", "summary": "Tidak ada jawaban contoh untuk kode ini.",
                    "reason": "Mode contoh hanya mengenal situs contoh.", "confidence": "low",
                    "citations": [], "edits": [], "tests": []}.items() if name in fields}
            # Before any file is read, only the file list is available to recognise the site.
            known = set(texts)
            hit = hit or next((e for e in self.entries() if known.issuperset(e["select"])), None)
            chosen = hit["select"] if hit else []
        except (KeyError, TypeError, AttributeError):
            raise ModelError("unavailable", "answers.json has the wrong shape") from None
        lists = [name for name, field in fields.items() if field.get("type") == "array"]
        if len(lists) != 1:
            raise ModelError("invalid", "no single list to fill")
        return {name: chosen if name == lists[0] else "Pilihan contoh." for name in fields}


def kit_files():
    return [Path(item) / "answers.json" for item in os.environ.get("TARA_SCRIPTS", "").split(os.pathsep) if item]
