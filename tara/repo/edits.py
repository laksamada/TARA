"""Exact find and replace on pinned files, turned into a patch that git apply accepts."""
import ast
import json
import re
import warnings
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from tara.core.text import CONTROL

from . import policy

FILES, LINES, EDITS = 5, 200, 40
CONTEXT = 3
HUNK = re.compile(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@")
# A lone carriage return, U+0085, U+2028 and U+2029 end a line for some languages but not on the review page. The rest is blank.
HIDDEN = re.compile(CONTROL.pattern + r"|\r(?!\n)|[\u0085\u2028\u2029\u00ad\u034f\u115f\u1160\u3164\uffa0]"
                    # The emoji mark belongs behind a symbol or digit. U+2139 is a symbol that counts as a letter.
                    r"|(?<=[^\W\d_\u2139])\ufe0f|(?<=[\s\ufe0f])\ufe0f")
WIDE = re.compile(r"(?<=\S)[^\S\n]{41,}(?=\S)")      # room to push code out of sight
NO_NEWLINE = "\\ No newline at end of file\n"


class EditError(ValueError):
    """`hint` goes back to the model. `text` is the same reason for a person."""
    def __init__(self, hint, text):
        super().__init__(hint)
        self.hint, self.text = hint, text


@dataclass(frozen=True)
class Patch:
    diff: str
    files: list         # {path, added, removed, sensitive}
    texts: dict         # path -> edited text


def windows(text):
    """Every line ends in CRLF, so the endings can be hidden from the model and restored exactly."""
    return "\r\n" in text and text.count("\n") == text.count("\r\n")


def view(text):
    """A file as the model sees it."""
    text = text.removeprefix("\ufeff")
    return text.replace("\r\n", "\n") if windows(text) else text


def lines(text):
    """Split like Git does: only at line feeds. splitlines() would also break at form feeds and others."""
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def _place(path, text, find, replace):
    """Offsets of one edit in the pinned file, with that file's own line endings."""
    if windows(text):
        find, replace = (re.sub(r"\r?\n", "\r\n", part) for part in (find, replace))
    if not find.strip():
        raise EditError(f"{path}: find is empty.", f"Potongan yang dicari di {path} kosong.")
    if find == replace:
        raise EditError(f"{path}: replace is identical to find.", f"Perubahan di {path} tidak mengubah apa pun.")
    at = text.find(find)
    if at < 0:
        raise EditError(f"{path}: find does not occur in the file. Copy the characters exactly, including indentation.",
                        f"Potongan yang mau diubah tidak ada di {path}.")
    if text.find(find, at + 1) >= 0:
        raise EditError(f"{path}: find occurs more than once. Include more surrounding lines.",
                        f"Potongan yang mau diubah muncul lebih dari sekali di {path}.")
    return at, at + len(find), replace


def _parses(path, text):
    kind = policy.extension(path)
    try:
        if kind in ("py", "pyi"):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(text.removeprefix("\ufeff"))
        elif kind == "json":
            json.loads(text.removeprefix("\ufeff"))
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return True


def _edited(path, text, edits):
    spans = sorted(_place(path, text, e["find"], e["replace"]) for e in edits)
    joined = []
    for start, end, replace in spans:
        if joined and start < joined[-1][1]:
            raise EditError(f"{path}: two edits overlap. Merge them into one.", f"Dua perubahan di {path} saling menimpa.")
        # Edits that touch count as one, because together they can hide what neither hides alone.
        if joined and start == joined[-1][1]:
            start, _, before = joined.pop()
            replace = before + replace
        joined.append((start, end, replace))
    parts, at = [], 0
    for start, end, replace in joined:
        # Invisible characters can make a change read differently from what it does.
        count = lambda part: Counter(HIDDEN.findall(text[max(0, start - 1):start] + part + text[end:end + 1]))
        if count(replace) - count(text[start:end]):
            raise EditError(f"{path}: replace contains invisible control characters.",
                            f"Perubahan di {path} berisi karakter yang tidak terlihat.")
        line, rest = text.rfind("\n", 0, start) + 1, text[end:].split("\n", 1)[0]
        if len(WIDE.findall(text[line:start] + replace + rest)) > len(WIDE.findall(text[line:end] + rest)):
            raise EditError(f"{path}: replace contains a very long run of spaces inside a line.",
                            f"Perubahan di {path} berisi deretan spasi yang bisa menyembunyikan kode.")
        parts += [text[at:start], replace]
        at = end
    result = "".join(parts) + text[at:]
    if not result.strip():
        raise EditError(f"{path}: the file would become empty.", f"Perubahan ini mengosongkan {path}.")
    # Files that already failed to parse, such as Python 2 or JSON with comments, prove nothing.
    if _parses(path, text) and not _parses(path, result):
        raise EditError(f"{path}: the file no longer parses after the edits.", f"{path} tidak lagi sah sesudah diubah.")
    if len(policy.secrets(path, result)) > len(policy.secrets(path, text)):
        raise EditError(f"{path}: replace contains something that looks like a password or key.",
                        f"Perubahan di {path} berisi sesuatu yang mirip kata sandi atau kunci.")
    return result


def diff(path, old, new):
    """Return (unified diff, added, removed)."""
    a, b = lines(old), lines(new)
    # Equal ends are cut first, so a small change in a long file stays cheap to compare.
    head = 0
    while head < min(len(a), len(b)) and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < min(len(a), len(b)) - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    matcher = SequenceMatcher(None, a[head:len(a) - tail], b[head:len(b) - tail])
    changes = [(i1 + head, i2 + head, j1 + head, j2 + head) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]
    hunks = []
    for change in changes:
        if hunks and change[0] - hunks[-1][-1][1] <= 2 * CONTEXT:
            hunks[-1].append(change)
        else:
            hunks.append([change])
    # A tab ends the name, as Git itself writes it when the path contains spaces.
    end = "\t\n" if " " in path else "\n"
    out, added, removed = [f"--- a/{path}{end}+++ b/{path}{end}"], 0, 0
    put = lambda mark, line: out.append(mark + (line if line.endswith("\n") else line + "\n" + NO_NEWLINE))
    for hunk in hunks:
        first, last = hunk[0], hunk[-1]
        i1, i2 = max(0, first[0] - CONTEXT), min(len(a), last[1] + CONTEXT)
        j1, j2 = first[2] - (first[0] - i1), last[3] + (i2 - last[1])
        out.append(f"@@ -{i1 + (i2 > i1)},{i2 - i1} +{j1 + (j2 > j1)},{j2 - j1} @@\n")
        at = i1
        for x1, x2, y1, y2 in hunk:
            for line in a[at:x1]:
                put(" ", line)
            for line in a[x1:x2]:
                put("-", line)
            for line in b[y1:y2]:
                put("+", line)
            added, removed, at = added + y2 - y1, removed + x2 - x1, x2
        for line in a[at:i2]:
            put(" ", line)
    return "".join(out), added, removed


def apply(patch, originals):
    """Apply a diff made by this module. Used to prove that the stored text says exactly what was validated."""
    result, path, source, at, out = {}, None, [], 0, []

    def close():
        if path is not None:
            result[path] = "".join(out + source[at:])
    todo = lines(patch)
    n = 0
    while n < len(todo):
        line = todo[n]
        n += 1
        if line.startswith("--- a/"):
            close()
            path, source, at, out = line[6:].rstrip("\n").removesuffix("\t"), None, 0, []
            source = lines(originals[path])
            if todo[n].rstrip("\n").removesuffix("\t") != "+++ b/" + path:
                raise ValueError("header")
            n += 1
            continue
        match = HUNK.match(line)
        if not match:
            raise ValueError("hunk")
        start, old, _, new = map(int, match.groups())
        start -= 1 if old else 0
        out += source[at:start]
        at = start
        while old or new:
            mark, text = todo[n][0], todo[n][1:]
            n += 1
            if n < len(todo) and todo[n] == NO_NEWLINE:
                text = text[:-1]
                n += 1
            if mark in " -":
                if source[at] != text:
                    raise ValueError("context")
                at, old = at + 1, old - 1
            if mark in " +":
                out.append(text)
                new -= 1
    close()
    return result


def build(originals, edits):
    """Turn edits into a Patch. `originals` are the pinned files that were read; no other file can be edited."""
    if not edits:
        raise EditError("edits is empty although the verdict is fix.", "Model tidak menuliskan perubahannya.")
    if len(edits) > EDITS:
        raise EditError(f"Too many edits. At most {EDITS}.", "Perubahannya terlalu banyak.")
    grouped = {}
    for edit in edits:
        grouped.setdefault(edit["path"], []).append(edit)
    for path in grouped:
        # The path may be anything the model wrote, so it is only repeated once it is known.
        if path not in originals:
            raise EditError("An edit names a file that was not supplied. New files are not allowed.",
                            "Perubahan menyentuh berkas yang tidak dibaca Tara.")
        if not policy.changeable(path):
            raise EditError(f"{path}: this file may not be changed.", f"{path} termasuk berkas yang tidak boleh diubah lewat usulan.")
    if len(grouped) > FILES:
        raise EditError(f"Too many files. At most {FILES}.", f"Perubahannya menyentuh lebih dari {FILES} berkas.")
    whole, files, texts = "", [], {}
    for path in sorted(grouped):
        texts[path] = _edited(path, originals[path], grouped[path])
        part, added, removed = diff(path, originals[path], texts[path])
        whole += part
        files.append({"path": path, "added": added, "removed": removed,
                      "sensitive": policy.sensitive(path, originals[path] + "\n" + texts[path])})
    if sum(f["added"] + f["removed"] for f in files) > LINES:
        raise EditError(f"Too many changed lines. At most {LINES} added and removed lines together.",
                        f"Perubahannya lebih dari {LINES} baris.")
    try:
        proven = apply(whole, originals) == texts
    except (ValueError, IndexError, KeyError):
        proven = False
    if not proven:
        raise EditError("The edits could not be turned into a patch.", "Perubahan ini tidak bisa dibuat menjadi patch yang tepat.")
    return Patch(whole, files, texts)
