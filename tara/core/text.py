"""Masking and secret detection. Reports are masked and kept. Code with a secret is withheld."""
import re
import unicodedata

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff"
                     r"\ud800-\udfff\U000e0000-\U000e007f]")
MARK = {"email": "[email disamarkan]", "tautan": "[tautan disamarkan]",
        "nomor": "[nomor disamarkan]", "rahasia": "[rahasia disamarkan]"}

# Specific token shapes first. Each pattern must be safe on long hostile input.
TOKENS = [re.compile(p) for p in (
    r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----",
    r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA)[0-9A-Z]{16}\b",
    r"\bgh[pousr]_[A-Za-z0-9_]{20,400}", r"\bgithub_pat_[A-Za-z0-9_]{20,400}", r"\bglpat-[A-Za-z0-9_-]{18,100}",
    r"\bxox[abeoprs]-[A-Za-z0-9-]{10,200}", r"\bhttps://hooks\.slack\.com/services/[A-Za-z0-9/]{20,100}",
    r"\bsk-(?:or-|ant-|proj-)?[A-Za-z0-9_-]{16,300}", r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,200}",
    r"\bAIza[0-9A-Za-z_-]{35}", r"\bnpm_[A-Za-z0-9]{30,80}", r"\bpypi-[A-Za-z0-9_-]{40,300}",
    r"\bSG\.[A-Za-z0-9_-]{16,64}\.[A-Za-z0-9_-]{16,64}",
    r"\beyJ[A-Za-z0-9_-]{8,2000}\.[A-Za-z0-9_-]{8,4000}\.[A-Za-z0-9_-]{8,1000}",
    r"\b[a-z][a-z0-9+.-]{1,20}://[^\s:/@'\"]{1,100}:[^\s/@'\"]{3,200}@[^\s'\"]{3,200}",
)]
NAME = (r"(?:[A-Za-z0-9_.-]{0,40}(?:password|passwd|passphrase|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|"
        r"auth[_-]?token|access[_-]?token|refresh[_-]?token|client[_-]?secret|credential)s?[A-Za-z0-9_-]{0,20}"
        r"|[A-Z0-9_]{0,40}(?:_PASS|_TOKEN|_PWD)|kata sandi|sandi)")
ASSIGN = re.compile(r"(?i:" + NAME.replace("[A-Z0-9_]", "[A-Za-z0-9_]") + r")[\"'\]]{0,3}\s{0,4}(?::=|=>|[:=])\s{0,4}"
                    r"(?P<quote>[\"'`]?)(?P<value>[^\s\"'`,;)}]{4,300})")
BEARER = re.compile(r"(?i)\b(?:bearer|basic)\s+(?P<value>[A-Za-z0-9._~+/=-]{12,2000})")
SPOKEN = re.compile(r"(?i)\b(?:password|kata sandi|sandi|otp|pin|cvv|token|kode masuk)(?:nya|ku|\s+saya)?"
                    r"\s*(?:adalah|yaitu|itu|is|:|=)\s*(?P<value>[^\s,;]{3,200})")
# "otp nya 771204", "password saya kopi99": no separator, so the value must contain a digit.
CASUAL = re.compile(r"(?i)\b(?:kode\s+)?(?:password|passwd|kata sandi|sandi|otp|pin|cvv|kode masuk|kode verifikasi)"
                    r"(?:\s?nya|\s?ku|\s+(?:saya|aku|gue|gw|akun|my|is|code)){0,3}\s+"
                    r"(?P<value>(?=[^\s,;]{0,60}\d)[^\s,;]{3,60})")
# Names, lookups and placeholders are how careful code refers to a secret without containing one.
REFERENCE = re.compile(r"(?i)^(?:os\.|process\.|env[.(\[]|getenv|settings\.|config\.|self\.|this\.|request\.|req\.|"
                       r"\$\{?|%\(|\{\{?|<|\[|\(|none\b|null\b|undefined\b|true\b|false\b|str\b|string\b|bytes\b|"
                       r"field\(|required|optional|x{3,}|\*{3,}|\.{3}|changeme|your[_-]|example|placeholder|dummy)")
ENV_LINE = re.compile(r"^\s*(?:export\s+|set\s+)?[A-Z][A-Z0-9_]*=\S+\s*$")
CALL = re.compile(r"^[A-Za-z_][\w.]*[(\[.]|^[A-Za-z_]\w*$")

EMAIL = re.compile(r"[^\s@<>()\[\],;:\"']{1,64}@[^\s@<>()\[\],;:\"']{1,200}\.[^\s@<>()\[\],;:\"'.]{2,24}")
URL = re.compile(r"(?i)\b(?:https?|wss?|ftp)://[^\s<>\"']{1,2000}|\bwww\.[^\s<>\"']{3,2000}")
PHONE = re.compile(r"(?<![\w.:/-])\+?\d(?:[ .()-]{0,2}\d){8,18}(?![\w:/-])")
LONG = re.compile(r"\b(?=[A-Za-z0-9_-]{32,}\b)(?=[A-Za-z_-]*\d)(?=[\d_-]*[A-Za-z])[A-Za-z0-9_-]{32,400}\b")


def tidy(text, *, lines=True):
    """Normalise and drop invisible characters that can hide instructions."""
    text = CONTROL.sub("", unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")))
    if not lines:
        return " ".join(text.split())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(re.sub(r"[^\S\n]+", " ", line).rstrip() for line in text.split("\n"))).strip()


def _assigned(match, code):
    value = match["value"]
    if REFERENCE.match(value):
        return False
    # In source, an unquoted name or call is a reference. In .env style text it is a value.
    return not (code and not match["quote"] and CALL.match(value))


def secrets_in(text, *, code=True):
    """Line numbers that look like they contain a secret. Never returns the value."""
    hits = set()
    for number, line in enumerate(text.split("\n"), 1):
        line = line[:20000]
        source = code and not ENV_LINE.match(line)
        if (any(p.search(line) for p in TOKENS) or any(_assigned(m, source) for m in ASSIGN.finditer(line))
                or any(not REFERENCE.match(m["value"]) and re.search(r"\d", m["value"]) for m in BEARER.finditer(line))):
            hits.add(number)
    return sorted(hits)


def mask(text):
    """Return masked text and the kinds that were masked, in a fixed order."""
    kinds = set()

    def hide(kind):
        def replace(match):
            kinds.add(kind)
            if "value" in match.re.groupindex:  # keep the words around the value
                start, end = match.span("value")
                return match[0][:start-match.start()] + MARK[kind] + match[0][end-match.start():]
            return MARK[kind]
        return replace

    for pattern in TOKENS:
        text = pattern.sub(hide("rahasia"), text)
    for pattern in (BEARER, SPOKEN, CASUAL):
        text = pattern.sub(lambda m: m[0] if m["value"].startswith("[") else hide("rahasia")(m), text)
    text = ASSIGN.sub(lambda m: hide("rahasia")(m) if _assigned(m, False) else m[0], text)
    text = URL.sub(hide("tautan"), text)
    text = EMAIL.sub(hide("email"), text)
    text = PHONE.sub(hide("nomor"), text)
    text = LONG.sub(hide("rahasia"), text)
    return text, [k for k in MARK if k in kinds]


def only_masks(text):
    for value in MARK.values():
        text = text.replace(value, "")
    return not re.search(r"\w", text)


def clean_path(path):
    """Keep the route, drop queries and anything that may identify a person or record."""
    path = CONTROL.sub("", path).split("?")[0].split("#")[0][:500]
    parts = []
    for part in path.split("/"):
        if (len(part) > 24 or "@" in part or "%40" in part.lower() or re.fullmatch(r"\d+", part)
                or re.search(r"\d{4,}", part)
                or re.fullmatch(r"(?i)[0-9a-f]{8,}", part) and re.search(r"\d", part)
                or re.fullmatch(r"(?i)[a-z]{1,6}[-_](?=\w*\d)\w{3,}", part) and not re.fullmatch(r"(?i)v[-_]?\d{1,2}", part)):
            part = ":id"
        parts.append(part)
    return ("/".join(parts) or "/")[:300]
