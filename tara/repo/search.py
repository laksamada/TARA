"""Rank the files of a snapshot by what the browser and the server recorded, then by the reporter's words."""
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from . import policy
from .base import FILE_BYTES

READ_BYTES = 24 * 1024 * 1024
HIT_FILES, HITS_EACH, HIT_WIDTH = 30, 5, 200
SCANNED = 3 * HIT_FILES     # A repository full of withheld files must not keep the only worker busy.
LINE = 2000         # Longer lines are data or generated code.

SCRIPT = "js|jsx|mjs|cjs|ts|tsx|mts|cts|vue|svelte|astro|py|php|phtml|rb|erb|go|rs|java|kt|scala|cs|fs|vb|swift|dart|ex|exs|lua|pl|c|cc|cpp|h|html|twig"
QUOTED_FILE = re.compile(r'File "([^"\n]{1,400})", line (\d{1,7})')
FRAME = re.compile(r"([^\s\"'()<>|,;@]{1,300}?\.(?:" + SCRIPT + r"))(?:\?[^\s:()]{0,200})?(?:[\"']?,? (?:on )?line |:line |:|\()(\d{1,7})")
CALLER = re.compile(r"^\s*(?:at (?:async |new )?([\w$.<>]{2,120}) \(|([\w$./<]{2,120})@)|, in ([A-Za-z_]\w{1,100})\s*$", re.M)
BUILD = re.compile(r"[.-](?:(?=[A-Za-z_]*\d)[A-Za-z0-9_]{6,}|(?=[A-Za-z0-9_]*[a-z])(?=[A-Za-z0-9_]*[A-Z])[A-Za-z0-9_]{8,}|min|bundle|chunk|prod)$")
QUOTES = re.compile(r"'([^'\n]{2,120})'|\"([^\"\n]{2,120})\"|`([^`\n]{2,120})`|“([^”\n]{2,120})”")
SUBJECT = re.compile(r"\b([A-Za-z_$][\w$]*(?:(?:\.|->|::)[A-Za-z_$][\w$]*)*)(?:\(\))? is (?:undefined|null|not (?:a|an|defined|iterable|callable|subscriptable))\b")
DOTTED = re.compile(r"\b[A-Za-z_$][\w$]{1,60}(?:(?:\.|->|::)[A-Za-z_$][\w$]{1,60}){1,5}\b")
NAME = re.compile(r"[A-Za-z_$][\w$]*")
CLASS = re.compile(r"^(?:Uncaught(?: \(in promise\))? )?(?:[\w.\\]*(?:Error|Exception|Warning)\b:?)?\s*")
LITERAL = re.compile(r"(?:(?P<call>[A-Za-z_]\w{0,40})\s{0,3}\(?\s{0,3}(?:[a-z_]{1,20}\s?=\s?)?[rbuf]?)?"
                     r"(?P<q>[\"'`])(?P<path>[^\"'`\n]{1,200})(?P=q)")
VERBS = {"get", "post", "put", "patch", "delete"}
DEFINES = VERBS | set("""options head all any use route path re_path url match add_url_rule api_route resource resources apiresource
    register mapping requestmapping getmapping postmapping putmapping patchmapping deletemapping handle handlefunc group prefix
    include_router scope namespace""".split())
WILD = re.compile(r"[:<{\[$*(]")
# Folders whose layout is the route table in Next.js, Nuxt, SvelteKit, Remix and similar tools.
ROOTS = {"pages", "app", "routes"}
ENDS = {"route", "page", "index", "+server", "+page", "+layout", "layout", "_index", "default"}
PLAIN = {"api", "rest", "ajax", "www", "web", "index", "public"}
COMMON = set("""undefined null none nonetype object function string number boolean array list dict length name value data this self
    true false type error exception prototype constructor default module exports arguments promise field""".split())
STOP = set("""yang untuk dengan dari pada saya kamu kami kita tidak bisa sudah belum masih juga tapi tetapi kalau karena atau akan agar saat
    waktu tadi lagi terus coba tolong mohon kenapa bagaimana gimana apakah kok nggak enggak padahal selalu muncul jadi mau sama setelah sebelum
    ketika halaman tombol error salah rusak gagal masalah website situs this that with from have does what when where your please there they
    cannot could would should about after before just into then than them were will been being also only some still here page button click""".split())


@dataclass(frozen=True)
class Clues:
    routes: tuple = ()      # (method or None, segments, weight)
    frames: tuple = ()      # (path as recorded, line)
    names: tuple = ()       # property and variable names from error messages
    phrases: tuple = ()     # literal text from error messages
    callers: tuple = ()     # function names from stacks
    words: tuple = ()       # what the reporter wrote


@dataclass
class Found:
    files: list                                     # every readable path, most relevant first
    scores: dict
    hits: list                                      # {path, line, text, why}
    lines: dict = field(default_factory=dict)       # path -> interesting line numbers, best first
    read: int = 0


def segments(path):
    """'/api/orders/{id}?x=1' -> ('api', 'orders', '*'). Parameters of every framework become '*'."""
    path = re.sub(r"\(\?P?<\w+>[^/]*\)|\$\{[^}]*\}", "*", path.strip().lstrip("^").rstrip("$"))
    path = re.sub(r"^[a-zA-Z][\w+.-]*://[^/]*", "", path).split("?")[0].split("#")[0]
    return tuple("*" if WILD.search(part) else part.lower() for part in path.split("/") if part)


def _unique(items, limit):
    return tuple(dict.fromkeys(items))[:limit]


def frames(text):
    found = [(m.start(), m[1], int(m[2])) for m in QUOTED_FILE.finditer(text)] + [(m.start(), m[1], int(m[2])) for m in FRAME.finditer(text)]
    return [(path, line) for _, path, line in sorted(found)]


def clues(*, messages=(), errors=(), requests=(), pages=(), traceback=""):
    """errors: (message, stack). requests: (method, path)."""
    stacks = [stack for _, stack in errors if stack]
    # The last lines of a traceback name the exception in Python, the first ones in most other languages.
    trace = [line.strip() for line in traceback.split("\n") if line.strip()]
    titles = [message for message, _ in errors] + [line for line in trace if re.match(r"[\w.\\]*(?:Error|Exception|Warning)\b", line)][-3:]
    places = [frame for stack in stacks for frame in frames(stack)]
    python = "Traceback (most recent call last)" in traceback
    places += reversed(frames(traceback)) if python else frames(traceback)
    names, phrases = [], []
    for title in titles:
        # A message written by the site's own developers is usually in the code word for word.
        body = CLASS.sub("", title, count=1).strip()
        quoted = [next(filter(None, m.groups())) for m in QUOTES.finditer(title)] + SUBJECT.findall(title) + DOTTED.findall(body)
        for part in quoted:
            pieces = re.split(r"\.|->|::", part)
            if all(NAME.fullmatch(piece) for piece in pieces):
                names += [piece for piece in reversed(pieces) if piece.lower() not in COMMON]
                phrases += [part] if len(pieces) > 1 else []
            elif len(part) >= 4:
                phrases.append(part)
        phrases += [body] if len(body) >= 6 else []
    callers = [next(filter(None, m.groups())) for text in [*stacks, traceback] for m in CALLER.finditer(text)]
    callers = [c.split(".")[-1].split("/")[-1] for c in callers]
    routes = [(method, segments(path), 1.0) for method, path in requests] + [(None, segments(path), 0.35) for path in pages]
    words = [w for text in messages for w in re.findall(r"[^\W\d_]{4,30}", text.lower()) if w not in STOP]
    return Clues(_unique([r for r in routes if r[1]], 12), _unique(places, 25), _unique(names, 12), _unique(phrases, 12),
                 _unique([c for c in callers if len(c) >= 4 and NAME.fullmatch(c) and c.lower() not in COMMON], 12), _unique(words, 15))


def words(path):
    return set(re.findall(r"[a-z]+|\d+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", path).lower()))


def _forms(word):
    """Singular and plural are close enough to connect /orders with OrderController."""
    return {word, word + "s", word.removesuffix("s"), word.removesuffix("ies") + "y" if word.endswith("ies") else word}


def stems(name):
    """'checkout-BxK2f9.min.js' -> {'checkout-bxk2f9.min', ..., 'checkout'}: the names it may have had before bundling."""
    stem, found = name.rsplit(".", 1)[0], set()
    while stem and stem.lower() not in found:
        found.add(stem.lower())
        stem = BUILD.sub("", stem)
    return found


def _file_route(path):
    parts = path.split("/")
    parts[-1] = re.sub(r"\.(?:get|post|put|patch|delete)$", "", parts[-1].rsplit(".", 1)[0])
    lower = [p.lower() for p in parts]
    at = max((i for i, p in enumerate(lower[:-1]) if p in ROOTS), default=None)
    if at is None:
        return None
    kept = [p for p in parts[at + 1:] if not re.fullmatch(r"\(.*\)|@.*", p)]
    if kept and kept[-1].lower().split(".")[0] in ENDS:
        kept.pop()
    if lower[at] == "routes" and len(kept) == 1 and "." in kept[0]:
        kept = kept[0].split(".")       # Remix writes orders.$id.pay
    return segments("/".join(kept))


def overlap(defined, asked):
    """How well a route definition explains a requested path, from 0 to 1. Routers are often mounted under a prefix."""
    size = len(defined)
    if not size or size > len(asked):
        return 0.0
    best = 0.0
    for part, weight in ((asked[-size:], 1.0), (asked[:size], 0.4 if size < len(asked) else 1.0)):
        fixed = sum(d == a for d, a in zip(defined, part) if d != "*")
        if fixed and fixed + defined.count("*") == size:
            best = max(best, weight * (fixed + 0.5 * defined.count("*")) / len(asked))
    return best


def _route_hits(line, routes):
    """The best (score, call name) of the route-like strings on one line."""
    best = 0.0
    for match in LITERAL.finditer(line):
        path, call = match["path"], (match["call"] or "").lower()
        if "/" not in path and call not in DEFINES:
            continue
        defined = segments(path)
        for method, asked, weight in routes:
            score = overlap(defined, asked) * weight
            if call not in DEFINES:
                score *= 0.5
            elif call in VERBS and method and call != method.lower():
                score *= 0.4
            best = max(best, score)
    return best


def _by_frame(paths, places):
    """Connect recorded file names to repository files. Returns {path: score} and {path: lines}."""
    exact, bundled = defaultdict(list), defaultdict(list)
    for path in paths:
        name = path.rsplit("/", 1)[-1]
        exact[name.lower()].append(path)
        bundled[name.rsplit(".", 1)[0].lower()].append(path)
    scores, lines = defaultdict(float), defaultdict(list)
    for order, (recorded, line) in enumerate(places):
        parts = [p for p in re.split(r"[\\/]", recorded) if p not in ("", ".", "..")]
        if not parts:
            continue
        same = exact.get(parts[-1].lower(), [])
        depth = {p: _shared(p.split("/"), parts) for p in same}
        top = max(depth.values(), default=0)
        close = [p for p in same if depth[p] == top]
        direct = bool(close)
        if not close:
            close = [p for stem in stems(parts[-1]) - ENDS for p in bundled.get(stem, []) if policy.extension(p) in SCRIPT.split("|")]
        for path in close:
            # Many files share names such as index.js. A longer shared path or a unique name is what counts.
            scores[path] += 40 * 0.8 ** order * (1 if direct else 0.7) / len(close)
            if direct and len(close) == 1:
                lines[path].append(line)
    return scores, lines


def _shared(path, recorded):
    count = 0
    for a, b in zip(reversed(path), reversed(recorded)):
        if a.lower() != b.lower():
            break
        count += 1
    return count


def _kind(path):
    """Tests, documents and styles explain a failure less often than the code itself."""
    low = path.lower()
    if re.search(r"(?:^|/)(?:tests?|spec|specs|__tests__|e2e|fixtures|mocks?|stories)/|[._-](?:test|spec|stories)\.|(?:^|/)test_", low):
        return 0.4
    kind = policy.extension(path)
    if kind in SCRIPT.split("|"):
        return 1.0
    if kind in ("sql", "graphql", "gql", "ejs", "hbs", "pug", "liquid", "jsp", "asp", "aspx", "cshtml"):
        return 0.8
    return 0.3 if kind in policy.CODE else 0.05


def _from_paths(paths, clue):
    """What file names alone say. This also decides which files are worth opening in a large repository."""
    scores, lines = _by_frame(paths, clue.frames)
    fixed = {}
    for _, asked, weight in clue.routes:
        for word in {w for s in asked if s != "*" for w in words(s) if len(w) >= 3 and w not in PLAIN}:
            for form in _forms(word):
                fixed[form] = max(weight, fixed.get(form, 0))
    said = {form for word in clue.words for form in _forms(word)}
    for path in paths:
        own = words(path)
        scores[path] += min(9, sum(5 * weight for word, weight in fixed.items() if word in own))
        scores[path] += min(4, 2 * len(said & own))
        layout = _file_route(path)
        if layout is not None:
            scores[path] += 30 * max((overlap(layout, asked) * weight for _, asked, weight in clue.routes), default=0)
        for _, asked, weight in clue.routes:
            # Sites without a router: /bayar.php is the file bayar.php.
            if asked and "." in asked[-1] and path.lower().split("/")[-len(asked):] == list(asked):
                scores[path] += 30 * weight
    return scores, lines


def rank(snapshot, clue):
    """Rank every readable file. Reads at most `snapshot.bulk` files and READ_BYTES in total."""
    entries = snapshot.files()
    paths = [e.path for e in entries]
    scores, lines = _from_paths(paths, clue)
    order = lambda path: (-scores[path] * _kind(path), -_kind(path), path.count("/"), path)
    size, chosen, room = {e.path: e.size for e in entries}, [], READ_BYTES
    for path in sorted(paths, key=order):
        if len(chosen) >= snapshot.bulk:
            break
        if _kind(path) >= 0.1 and size[path] <= min(room, FILE_BYTES):
            chosen.append(path)
            room -= size[path]
    texts = snapshot.texts(chosen)

    static = {s for _, asked, _ in clue.routes for s in asked if s != "*"}
    terms = ([("name", t, 14) for t in clue.names] + [("phrase", t, 25) for t in clue.phrases]
             + [("caller", t, 12) for t in clue.callers] + [("word", t, 3) for t in clue.words])
    seen, lowered = defaultdict(list), {}
    for path, text in texts.items():
        low = lowered[path] = text.lower()
        for index, (kind, term, _) in enumerate(terms):
            if term in text if kind in ("name", "caller", "phrase") else term in low:
                seen[index].append(path)
    notes = defaultdict(dict)       # path -> {line number: (weight, reason)}
    exact = {"name": "nama dari pesan error", "phrase": "teks pesan error", "caller": "fungsi dari stack", "word": "kata pelapor"}
    for index, (kind, term, weight) in enumerate(terms):
        worth = weight / (1 + math.log(max(1, len(seen[index])))) if len(seen[index]) else 0
        # A function name counts where it is called, defined or assigned. Alone it is often an ordinary word.
        whole = {"name": r"(?![\w$])", "caller": r"\s{0,3}[(=:]"}.get(kind)
        pattern = re.compile(r"(?<![\w$])" + re.escape(term) + whole if whole else re.escape(term),
                             0 if kind != "word" else re.I)
        for path in seen[index]:
            found = _lines(texts[path], pattern)
            if found:
                scores[path] += worth
                for number, line in found:
                    # Reading a property is closer to "reading 'x'" than any other use of the word.
                    access = kind == "name" and re.search(r"(?:\.|->|\[[\"'])" + re.escape(term), line)
                    _note(notes[path], number, worth * (1.3 if access else 1), exact[kind])
    if static:
        for path, low in lowered.items():
            if not any(s in low for s in static):
                continue
            best = 0.0
            for number, line in enumerate(texts[path].split("\n"), 1):
                if len(line) <= LINE and any(s in line.lower() for s in static):
                    score = _route_hits(line, clue.routes)
                    if score > 0:
                        _note(notes[path], number, 30 * score, "alamat permintaan")
                        best = max(best, score)
            scores[path] += 30 * best
    for path, numbers in lines.items():
        for number in numbers:
            _note(notes[path], number, 40, "baris dari stack")

    ranked = sorted(paths, key=order)
    hits, focus, scanned = [], {}, 0
    for path in ranked:
        if not notes.get(path) or path not in texts:
            continue
        best = sorted(notes[path].items(), key=lambda item: (-item[1][0], item[0]))
        focus[path] = [number for number, _ in best]
        # Lines go to the first model call, before whole files are chosen and scanned.
        if len({h["path"] for h in hits}) >= HIT_FILES or scanned >= SCANNED:
            continue
        scanned += 1
        if policy.withheld(path, texts[path]) is None:
            source = texts[path].split("\n")
            hits += [{"path": path, "line": n, "text": source[n - 1].strip()[:HIT_WIDTH], "why": why}
                     for n, (_, why) in sorted(best[:HITS_EACH]) if n <= len(source) and source[n - 1].strip()]
    return Found(ranked, dict(scores), hits, focus, len(texts))


def _lines(text, pattern):
    """Matching lines as (number, line), at most 20."""
    found, number, at = [], 1, 0
    for match in pattern.finditer(text):
        number += text.count("\n", at, match.start())
        at = match.start()
        if found and found[-1][0] == number:
            continue
        start, end = text.rfind("\n", 0, at) + 1, text.find("\n", at)
        line = text[start:end if end >= 0 else len(text)]
        if len(line) <= LINE:
            found.append((number, line))
        if len(found) >= 20:
            break
    return found


def _note(notes, number, weight, reason):
    old = notes.get(number, (0, reason))
    notes[number] = (old[0] + weight, reason if weight > old[0] else old[1])
