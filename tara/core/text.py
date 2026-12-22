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
    r"\b(?:SB-)?Mid-server-[A-Za-z0-9_-]{16,100}", r"\bxnd_(?:production|development)_[A-Za-z0-9]{16,200}",
    r"\bbase64:[A-Za-z0-9+/]{43}=", r"(?<!\d)\d{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])",      # Laravel, Telegram
    r"\beyJ[A-Za-z0-9_-]{8,2000}\.[A-Za-z0-9_-]{8,4000}\.[A-Za-z0-9_-]{8,1000}",
    r"\b[a-z][a-z0-9+.-]{1,20}://[^\s:/@'\"]{1,100}:[^\s/@'\"]{3,200}@[^\s'\"]{3,200}",
)]
_KEY = (r"password|passwd|passphrase|pwd|secret|(?:api|access|private|server|encryption|signing|app)[_-]?key|"
        r"(?:auth|access|refresh)[_-]?token|credential")
# What stands before the word does not matter. Matching it as well made long lines slow.
NAME = (r"(?:(?:" + _KEY + r")s?[A-Za-z0-9_-]{0,20}|_(?:pass|token|pwd)|(?<![A-Za-z0-9_-])pass(?! :)|(?-i:(?<=[a-z])Pass)|sandi)")
ASSIGN = re.compile(r"(?i:" + NAME + r")[\"'\]]{0,3}\s{0,4}(?::=|=>|[:=])\s{0,4}(?P<quote>[\"'`]?)(?P<value>[^\s\"'`,;)}]{4,300})")
# PHP constants, and passwords inside a connection string.
LITERALS = [re.compile(p) for p in (
    r"(?i)\bdefine\(\s{0,4}[\"'][A-Z0-9_]{0,40}(?:" + _KEY + r"|_pass|_token)[A-Z0-9_]{0,20}[\"']\s{0,4},\s{0,4}[\"'](?P<value>[^\"'\s]{4,300})[\"']",
    r"(?i)[\"'](?:[\w .:/-]{1,60}=[^;\"'\n]{0,200};){1,12}\s{0,4}(?:password|pwd)\s{0,4}=\s{0,4}(?P<value>[^\s;\"'%]{3,300})",
    # XML elements and attributes, and the Dockerfile form without "=".
    r"(?i)<[\w.:-]{0,40}(?:" + _KEY + r"|\bpass|_pass|_token)[\w.-]{0,20}(?:\s[^<>]{0,100})?>\s{0,4}(?P<value>[^\s<>]{4,300})\s{0,4}</",
    r"(?i)\b(?:name|key)\s?=\s?[\"'][\w.:-]{0,40}(?:" + _KEY + r"|\bpass|_pass|_token)[\w.-]{0,20}[\"']\s{1,4}value\s?=\s?[\"'](?P<value>[^\s\"']{4,300})[\"']",
    r"(?i)^\s{0,20}(?-i:ENV)\s{1,4}[A-Z0-9_]{0,40}(?:" + _KEY + r"|_pass|_token)[A-Z0-9_]{0,20}\s{1,8}[\"']?(?P<value>[^\s\"'=/][^\s\"']{3,300})",
)]
# The third argument is the password. These calls are often spread over several lines.
_ARGUMENT = r"(?:[^,()\"']|\"[^\"\n]{0,200}\"|'[^'\n]{0,200}'|\([^()\n]{0,100}\)){1,60}"
CONNECT = re.compile(r"(?i)\b(?:mysqli?_connect|new\s{1,4}\\?(?:mysqli|PDO))\s{0,4}\(" + _ARGUMENT + "," + _ARGUMENT
                     + r",\s{0,80}[\"'](?P<value>[^\"'\n]{1,300})[\"']")
BEARER = re.compile(r"(?i)\b(?:bearer|basic)\s+(?P<value>[A-Za-z0-9._~+/=-]{12,2000})")
# Words that follow "password" in a complaint or a validation message. A value that only starts with one is still masked.
ORDINARY = (r"(?!(?:tidak|tak|gak?|ngg?ak?|enggak|bukan|belum|sudah|udah|selalu|masih|sering|kadang|terus|tetap|malah|langsung|tiba-tiba"
            r"|salah|benar|betul|bener|sama|lama|baru|kosong|wajib|harus|perlu|bisa|gagal|error|rusak|hilang|lupa|ditolak|diterima|diminta"
            r"|dikirim|terkirim|muncul|berubah|diganti|ganti|direset|reset|kedaluwarsa|kadaluarsa|terlalu|minimal|maksimal|kurang|harap"
            r"|mohon|silakan|isi|diisi|saya|yang|untuk|dan|atau|tapi|karena|kalau|apa|apakah|kenapa|hal|kata|sandi|password"
            r"|not|no|never|invalid|valid|required|optional|expired|incorrect|wrong|missing|empty|blank|weak|too|must|should|cannot|can't"
            r"|already|still|always|only|the|this|field|please|undefined|null|none|nan|true|false)[.!?)]{0,5}(?:[\s,;]|$)"
            r"|\d{1,3}(?:-\d{1,3})?(?:%|\s?(?:x|detik|menit|karakter|huruf|angka|digit)\b|\s?(?:kali|jam|hari)\b(?!\s(?:ini|\d))))")
# Three digits after these words are the code itself, also in "cvv 123 hari ini ditolak".
SHORT = re.compile(r"(?i)\b(?:cv[vc]|pin(?!\D{0,20}\d{3}\s?(?:detik|menit)\b))(?:\s?(?:nya|ku|saya|aku|kartu)){0,3}\s{0,4}"
                   r"(?:(?:adalah|yaitu|itu|is|:|=)\s{0,4})?(?P<value>\d{3,8})(?=[.,;!?)]{0,5}(?:\s|$))")
SPOKEN = re.compile(r"(?i)\b(?:password|pw|kata sandi|sandi|otp|pin|cvv|token|kode masuk)(?:nya|ku|\s+saya)?"
                    # "password itu selalu ditolak" is speech, so after "itu" the value needs a digit or a symbol.
                    r"\s*(?:(?:adalah|yaitu|is|itu\s*[:=]|:|=)\s*|itu\s+(?=[^\s,;]{0,60}[\d@#$%&*_]))"
                    + ORDINARY + r"(?P<value>[^\s,;]{3,200})")
# "otp nya 771204", "password saya kopi99": no separator, so the value must contain a digit.
CASUAL = re.compile(r"(?i)\b(?:kode\s+)?(?:password|passwd|pw|kata sandi|sandi|otp|pin|cvv|kode masuk|kode verifikasi)"
                    r"(?:\s?nya|\s?ku|\s+(?:saya|aku|gue|gw|akun|my|is|code)){0,3}\s+"
                    + ORDINARY + r"(?P<value>(?=[^\s,;]{0,60}\d)[^\s,;]{3,60})")
ORDINARY = re.compile("(?i)" + ORDINARY)
# Names, lookups and placeholders are how careful code refers to a secret without containing one.
REFERENCE = re.compile(r"(?i)^(?:os\.|process\.|env[.(\[]|getenv|settings\.|config\.|self\.|this\.|request\.|req\.|"
                       r"\$\{?|%\(|\{\{?|<|\[|\(|none\b|null\b|undefined\b|true\b|false\b|str\b|string\b|bytes\b|"
                       r"field\(|required|optional|x{3,}|\*{3,}|\.{3}|changeme|your[_-]|example|placeholder|dummy)")
ENV_LINE = re.compile(r"^\s*(?:export\s+|set\s+)?[A-Z][A-Z0-9_]*=\S+\s*$")
CALL = re.compile(r"^[A-Za-z_][\w.]*[(\[.]|^[A-Za-z_]\w*$")

EMAIL = re.compile(r"[^\s@<>()\[\],;:\"']{1,64}@[^\s@<>()\[\],;:\"']{1,200}\.[^\s@<>()\[\],;:\"'.]{2,24}")
URL = re.compile(r"(?i)\b(?:https?|wss?|ftp)://[^\s<>\"']{1,2000}|\bwww\.[^\s<>\"']{3,2000}")
_GAP = r"[ .()\u2010-\u2015-]{0,2}"
_WIDE = r"[ ./()\u2010-\u2015-]{0,3}"      # room for "0812 - 3456 - 7890"
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
_DAY, _MONTH = r"(?:0?[1-9]|[12]\d|3[01])", r"(?:0?[1-9]|1[0-2])"
_CLOCK = r"(?:[01]?\d|2[0-3])[.:][0-5]\d"
_SUM = r"[1-9]\d{0,2}(?:\.\d{3})"
# Amounts, dates and addresses are what a report is about. Only they are kept, not the digits next to them.
KEEP = re.compile("|".join((
    r"(?i:\b(?:rp|idr)\.? {0,2})(?:" + _SUM + r"+|[1-9]\d{0,11})(?!\.?\d)", r"(?<![\d.+-])[1-9]\d{3,11}(?i: ?rupiah)\b",
    r"(?<![\d./-])(?:" + _DAY + r"( ?[-./] ?)" + _MONTH + r"\1(?:(?:19|20)\d\d|2\d)|20\d\d([-./])" + _MONTH + r"\2" + _DAY + r")(?![.-]?\d)"
    r"(?:(?:,? |T)(?:[01]?\d|2[0-3])[.:][0-5]\d(?:[.:][0-5]\d)?(?![ .-]?\d))?",
    r"(?<![\d.:-])" + _CLOCK + r" ?[-\u2013] ?" + _CLOCK + r"(?![.:-]?\d)",
    r"(?<![\d.])(?:" + _OCTET + r"\.){3}" + _OCTET + r"(?!\.?\d)", r"(?<![\d.])[1-9]\d{1,2}\.0\.\d{3,5}\.\d{1,4}(?!\.?\d)",  # Chrome 143.0.7499.41
    r"(?<![\d+])(?<!\d[ .,/()\u2010-\u2015-])(?!62\.8|628(?:\.\d{3}){3})(?P<sum>" + _SUM + r"+(?:(?: ?[-\u2013] ?| )" + _SUM + r"+){1,3}|" + _SUM
    + r"{2,4})(?![.\u2013-]?\d)")))
# Digits in groups of three after these words are an account, a card or a phone, not an amount.
OWNED = re.compile(r"(?i)\b(?:(?P<amount>saldo|sisa|limit|tagihan|nominal|mutasi|harga)\s)?"
                   r"(?:no|nomor|nomer|(?:no)?rek|rekening|kartu|hp|wa|whatsapp|te?lpn?|telepon|telpon|va|virtual account|nik|ktp)"
                   r"(?:nya|ku)?[\s.:=#]{0,3}(?:(?:rekening|rek|kartu|hp|wa|va|kredit|debit|atm|bank|bca|bri|bni|bsi|btn|cimb|mandiri"
                   r"|permata|danamon|saya|aku|tujuan|itu|ini|adalah)[\s.:=#]{1,3}){0,4}$")
NUMBER = re.compile("|".join((
    # Indonesian mobile numbers and 16 digits (identity and bank cards) are certain enough to ignore what they touch.
    r"(?<![\d+])(?<!20\d\d[/.-])(?:\+?62" + _WIDE + r"|0" + _GAP.replace(".", "./", 1) + r")8\d(?:" + _WIDE + r"\d){6,10}(?<!\d\d \d)(?!\d)",
    # No identity or bank card number starts with 20, but order numbers made from a date do.
    r"(?<!\d)(?!20)\d{4}(?:[ .\u2010-\u2015-]?\d{4}){3}(?!\d)",
    r"(?:(?<![\w./-])(?<!\d:)|(?<=\b[Nn]o\.)|(?<=\b[Rr]ek\.))\+?\d(?:" + _GAP + r"\d){8,18}(?<!\d\d \d)(?![\w-]|[:/]\d)")))
LONG = re.compile(r"\b(?=[A-Za-z_-]{0,400}\d)(?=[\d_-]{0,400}[A-Za-z])[A-Za-z0-9_-]{32,400}\b")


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
                or any(not REFERENCE.match(m["value"]) for p in LITERALS for m in p.finditer(line))
                or any(not REFERENCE.match(m["value"]) and re.search(r"\d", m["value"]) for m in BEARER.finditer(line))):
            hits.add(number)
    for match in CONNECT.finditer(text):
        if not REFERENCE.match(match["value"]):
            hits.add(text.count("\n", 0, match.start("value")) + 1)
    return sorted(hits)


def _hide_numbers(text, hide):
    parts, at = [], 0
    for kept in KEEP.finditer(text):
        owned = kept["sum"] and OWNED.search(text[max(0, kept.start() - 60):kept.start()])
        if owned and not (owned["amount"] and kept[0].endswith(".000")):
            continue
        parts += [NUMBER.sub(hide, text[at:kept.start()]), kept[0]]
        at = kept.end()
    return "".join(parts) + NUMBER.sub(hide, text[at:])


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
    for pattern in (BEARER, SHORT, SPOKEN, CASUAL):
        text = pattern.sub(lambda m: m[0] if m["value"].startswith("[") else hide("rahasia")(m), text)
    text = ASSIGN.sub(lambda m: hide("rahasia")(m) if _assigned(m, False) and (m["quote"] or ORDINARY.match(m.string, m.start("value")))
                      else m[0], text)
    text = URL.sub(hide("tautan"), text)
    text = EMAIL.sub(hide("email"), text)
    text = _hide_numbers(text, hide("nomor"))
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
