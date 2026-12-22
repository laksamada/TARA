"""Masking and secret detection. Reports are masked and kept. Code with a secret is withheld."""
import re
import unicodedata

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\u061c\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f"
                     r"\u2800\ufe00-\ufe0e\ufeff\ufff9-\ufffb\ud800-\udfff\U000e0000-\U000e007f\U000e0100-\U000e01ef]")
MARK = {"email": "[email disamarkan]", "tautan": "[tautan disamarkan]",
        "nomor": "[nomor disamarkan]", "rahasia": "[rahasia disamarkan]"}

# Specific token shapes first. Each pattern must be safe on long hostile input.
TOKENS = [re.compile(p) for p in (
    r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----",
    r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA)[0-9A-Z]{16}\b",
    r"\bgh[pousr]_[A-Za-z0-9_]{20,400}", r"\bgithub_pat_[A-Za-z0-9_]{20,400}", r"\bglpat-[A-Za-z0-9_-]{18,100}",
    r"\bxox[abeoprs]-[A-Za-z0-9-]{10,200}", r"\bhttps://hooks\.slack\.com/services/[A-Za-z0-9/]{20,100}",
    # In a key, digits touch letters. "sk-dosen-tetap-tahun-2026" is a file name.
    r"\bsk-(?=[A-Za-z0-9_-]{0,300}(?:[A-Za-z]\d|\d[A-Za-z]))(?:or-|ant-|proj-)?[A-Za-z0-9_-]{16,300}", r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,200}",
    r"\bhf_[A-Za-z0-9]{20,100}", r"\bgsk_[A-Za-z0-9]{20,100}", r"\bwhsec_[A-Za-z0-9+/=]{16,200}", r"\bshp(?:at|ca|pa|ss)_[A-Za-z0-9]{20,100}",
    r"\bGOCSPX-[A-Za-z0-9_-]{16,100}", r"\bdo[opr]_v1_[a-f0-9]{20,100}",
    r"\bhttps://(?:\w{1,20}\.)?discord(?:app)?\.com/api/(?:v\d{1,2}/)?webhooks/\d{5,30}/[A-Za-z0-9_-]{10,200}",
    r"\bAIza[0-9A-Za-z_-]{35}", r"\bnpm_[A-Za-z0-9]{30,80}", r"\bpypi-[A-Za-z0-9_-]{40,300}",
    r"\bSG\.[A-Za-z0-9_-]{16,64}\.[A-Za-z0-9_-]{16,64}",
    r"\b(?:SB-)?Mid-server-[A-Za-z0-9_-]{16,100}", r"\bxnd_(?:production|development)_[A-Za-z0-9]{16,200}",
    r"\bbase64:[A-Za-z0-9+/]{43}=", r"(?<!\d)\d{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])",      # Laravel, Telegram
    r"\beyJ[A-Za-z0-9_-]{8,2000}\.[A-Za-z0-9_-]{8,4000}\.[A-Za-z0-9_-]{8,1000}",
)]
_KEY = (r"password|passwd|passphrase|pwd|secret|(?:api|access|private|server|encryption|signing|app)[_-]?key|"
        r"(?:auth|access|refresh)[_-]?token|credential")
# What stands before the word does not matter. Matching it as well made long lines slow.
NAME = (r"(?:(?:" + _KEY + r")s?[A-Za-z0-9_-]{0,20}|_(?:pass|token|pwd)|(?<![A-Za-z0-9_-])pass(?! :)|(?-i:(?<=[a-z])Pass)|sandi)")
_PREFIX = r"(?:[bBrRuUfF]{1,2}(?=[\"'])|@(?=\"))?"      # b'...' in Python, @"..." in C#
ASSIGN = re.compile(r"(?i:" + NAME + r")[\"'\]]{0,3}\s{0,4}(?::=|=>|[:=])\s{0,4}" + _PREFIX + r"(?P<quote>[\"'`]?)(?P<value>[^\s\"'`,;)}]{4,300})")
# `name` is there when an error text can stand in the same place. Then a lower-case name needs a value that looks like a secret.
_NAMED = r"(?i:(?P<name>" + NAME + r"))"
# PHP constants, and passwords inside a connection string.
LITERALS = [re.compile(p) for p in (
    r"(?i)\bdefine\(\s{0,4}[\"'][A-Z0-9_]{0,40}(?:" + _KEY + r"|_pass|_token)[A-Z0-9_]{0,20}[\"']\s{0,4},\s{0,4}[\"'](?P<value>[^\"'\s]{4,300})[\"']",
    r"(?i)[\"'](?:[\w .:/-]{1,60}=[^;\"'\n]{0,200};){1,12}\s{0,4}(?:password|pwd)\s{0,4}=\s{0,4}(?P<value>[^\s;\"'%]{3,300})",
    # XML elements and attributes, and the Dockerfile form without "=".
    r"(?i)<[\w.:-]{0,40}(?:" + _KEY + r"|\bpass|_pass|_token)[\w.-]{0,20}(?:\s[^<>]{0,100})?>\s{0,4}(?P<value>[^\s<>]{4,300})\s{0,4}</",
    r"(?i)\b(?:name|key)\s?=\s?[\"'][\w.:-]{0,40}(?:" + _KEY + r"|\bpass|_pass|_token)[\w.-]{0,20}[\"']\s{1,4}value\s?=\s?[\"'](?P<value>[^\s\"']{4,300})[\"']",
    r"(?im)^\s{0,20}(?-i:ENV)\s{1,4}[A-Z0-9_]{0,40}(?:" + _KEY + r"|_pass|_token)[A-Z0-9_]{0,20}\s{1,8}[\"']?(?P<value>[^\s\"'=/][^\s\"']{3,300})",
    r"\b[a-z][a-z0-9+.-]{1,20}://[^\s:/@'\"]{0,100}:(?P<value>[^\s/@'\"]{3,200})@[^\s'\"]{3,200}",
    r"\b[\w.-]{1,60}:(?P<value>[^\s/@:'\"]{3,200})@(?:tcp|unix)\(",       # Go
    # Prose says "a library identified by 'name'". In SQL the account stands in quotes before it, or the words are capitals.
    r"(?i)\b(?:(?:(?-i:IDENTIFIED)|(?<=[\"'`]\s)identified)\s{1,4}(?:with\s{1,4}\S{1,40}\s{1,4})?by|with\s{1,4}(?:encrypted\s{1,4})?password)\s{1,4}[\"'](?P<value>[^\"'\n]{4,300})[\"']",
    r"\bdefine\(\s{0,4}[\"'](?:(?:SECURE_)?AUTH|LOGGED_IN|NONCE)_(?:KEY|SALT)[\"']\s{0,4},\s{0,4}[\"'](?P<value>[^\"'\n]{8,300})[\"']",     # WordPress
    # const apiKey: string = "...", PASSWORD: str = "...", var token string = "...", char password[] = "..."
    _NAMED + r"(?:\s{0,4}[?!]?:\s{0,4}[\w.<>\[\]|? ]{1,60}|\s{1,4}string\s{0,4}|\[\d{0,5}\]\s{0,4})=\s{0,4}" + _PREFIX
    + r"[\"'`](?P<value>[^\"'`\n]{4,300})[\"'`]",
    _NAMED + r"[\"'\])]{0,3}\s{0,4}(?:\|\||\?\?|\?:|\bor\b)=?\s{0,4}" + _PREFIX + r"[\"'`](?P<value>[^\"'`\n]{4,300})[\"'`]",
)]
# The third argument is the password. These calls are often spread over several lines.
_ARGUMENT = r"(?:[^,()\"']|\"[^\"\n]{0,200}\"|'[^'\n]{0,200}'|\([^()\n]{0,100}\)){1,60}"
_LAST = r"(?i:" + _KEY + r"|pass|token)(?:_?(?i:key)|s)?(?:_?\d{1,2})?"
ACROSS = [re.compile(p) for p in (
    r"(?i)\b(?:mysqli?_connect|new\s{1,4}\\?(?:mysqli|PDO)|(?:pymysql|MySQLdb)\.connect|getConnection)\s{0,4}\(" + _ARGUMENT + "," + _ARGUMENT
    + r",\s{0,80}[\"'](?P<value>[^\"'\n]{1,300})[\"']",
    # The value to use when the setting is missing: getenv("DB_PASSWORD", "...")
    r"(?i:env|environ|config|getProperty)(?:\.\w{2,12})?\(\s{0,80}[\"'](?P<name>[\w.-]{0,60}?" + _LAST + r")[\"']\s{0,4},\s{0,80}(?:\w{1,12}\s{0,2}=\s{0,2})?"
    + r"[\"'](?P<value>[^\"'\n]{4,300})[\"']",
    # The same in Compose and shell files, ${DB_PASSWORD:-...}, and in Spring, ${db.password:...}
    r"\$\{(?P<name>[\w.-]{0,60}?" + _LAST + r")(?::-?|-)(?P<value>[^\s\"'{}?+$][^\s\"'{}]{3,300})\}",
    # Kubernetes and similar lists of name and value.
    r"(?i:\bname)[\"']?\s?:\s?[\"']?[\w.-]{0,60}?" + _LAST + r"[\"']?\s{0,4},?\s{1,80}[\"']?(?i:value)[\"']?\s?:[ \t]{0,4}[\"']?(?P<value>[^\s\"'#]{4,300})",
    # The value stands on the line below the name.
    r"(?i:" + NAME + r")[\"'\]]{0,3}\s{0,4}(?::=|=>|[:=])[ \t]{0,4}\n\s{0,80}" + _PREFIX + r"[\"'`](?P<value>[^\"'`\n]{4,300})[\"'`]",
)]
# Only in settings. In code, the next line is the next statement.
BELOW = re.compile(r"(?i:" + NAME + r")[\"']?\s?:[ \t]{0,4}\n[ \t]{1,80}(?P<value>(?=[^\s:]{0,300}\d)[^\s:\"'#{\[-][^\s:\"']{3,300})[ \t]{0,4}(?=\n|$)")
BEARER = re.compile(r"(?i)\b(?:bearer|basic)\s+(?P<value>[A-Za-z0-9._~+/=-]{12,2000})")
# Words that follow "password" in a complaint or a validation message. A value that only starts with one is still masked.
ORDINARY = (r"(?!(?:tidak|tak|gak?|ngg?ak?|enggak|bukan|belum|sudah|udah|selalu|masih|sering|kadang|terus|tetap|malah|langsung|tiba-tiba"
            r"|salah|benar|betul|bener|sama|lama|baru|kosong|wajib|harus|perlu|bisa|gagal|error|rusak|hilang|lupa|ditolak|diterima|diminta"
            r"|dikirim|terkirim|muncul|berubah|diganti|ganti|direset|reset|kedaluwarsa|kadaluarsa|terlalu|minimal|maksimal|kurang|harap"
            r"|mohon|silakan|isi|diisi|saya|yang|untuk|dan|atau|tapi|karena|kalau|apa|apakah|kenapa|hal|kata|sandi|password"
            r"|not|no|never|invalid|valid|required|optional|expired|incorrect|wrong|missing|empty|blank|weak|too|must|should|cannot|can't"
            r"|already|still|always|only|the|this|field|please|undefined|null|none|nan|true|false|yes|string|number|boolean|expected|received"
            r"|rejected|refused|denied|locked|blocked|delayed|late|broken|disabled|enabled|hidden|visible|correct|accepted|reset|sent|shown|changed|used"
            r"|tombol|halaman|kolom|layar|menu|ikon|tautan|form|formulir)[.!?)\"'\u2019\u201d]{0,5}(?:[\s,;]|$)"
            r"|\d{1,3}(?:-\d{1,3})?(?:%(?:[\s.,;!?)]|$)|\s?(?:x|detik|menit|karakter|huruf|angka|digit)\b|\s?(?:kali|jam|hari)\b(?!\s(?:ini|\d))))")
_WORD = r"(?:pas{1,2}w(?:or?|er|r)?d|pw|pwd|(?:kata )?sandi)"      # with the usual typing errors
_HALVES = r"\d{3}[ -]\d{3}(?!\d)"
# Three digits after these words are the code itself, also in "cvv 123 hari ini ditolak".
SHORT = re.compile(r"(?i)\b(?:cv[vc]|pin(?!\D{0,20}\d{3}\s?(?:detik|menit)\b))(?:\s?(?:nya|ku|saya|aku|kartu|atm)){0,3}\s{0,4}"
                   r"(?:(?:adalah|yaitu|itu|is|:|=)\s{0,4})?(?P<value>" + _HALVES + r"|\d{3,8})(?=[.,;!?)]{0,5}(?:\s|$))")
SPOKEN = re.compile(r"(?i)\b(?:" + _WORD + r"|otp|pin|cvv|token|kode masuk|kode verifikasi|verification code)(?:nya|ku|\s+(?:saya|baru|lama)){0,2}"
                    # "password itu selalu ditolak" is speech, so after "itu" the value needs a digit or a symbol.
                    r"\s*(?:(?:adalah|yaitu|is|itu\s*[:=]|:|=)\s*|itu\s+(?=[^\s,;]{0,60}[\d@#$%&*_]))"
                    + ORDINARY + r"(?P<value>" + _HALVES + r"|[^\s,;]{3,200})")
# "otp nya 771204", "password akun budi kopi99": no separator, so the value must contain a digit. A time of day is no value.
CASUAL = re.compile(r"(?i)\b(?:kode\s+)?(?:" + _WORD + r"|otp|pin|cvv|kode masuk|kode verifikasi|verification code|my code)"
                    r"(?:\s?nya|\s?ku|\s+(?:saya|aku|gue|gw|my|is|code|yang|itu|adalah|lama|baru|login|atm|kartu|masuk|dikirim|terkirim|dikasih|dipakai|pakai"
                    r"|akun(?:\s+[^\W\d_]{2,20})?)){0,4}(?:\s*[:=]\s*|\s+)(?!(?:[01]?\d|2[0-3])[.:][0-5]\d(?!\w|[.:]\d))"
                    + ORDINARY + r"(?P<value>" + _HALVES + r"|(?=[^\s,;]{0,60}\d)[^\s,;]{3,60})")
_OWN = r"(?:\s?nya|\s?ku|\s+(?:saya|aku|gue|gw|akun|my|is|itu|adalah))"
_MIXED = r"(?=[^\s,;]{0,60}\d)(?=[^\s,;]{0,60}[A-Za-z])"
OWN = [re.compile(r"(?i)" + p) for p in (
    r"\b" + _WORD + _OWN + r"{0,3}\s*[:=]?\s*[\"'\u2018\u201c]" + ORDINARY + r"(?P<value>[^\s\"'\u2018\u2019\u201c\u201d]{3,60})[\"'\u2019\u201d]",
    # Alone, "pass" often means "when" and "kata kunci" is a search term.
    r"\b(?:pass|kata kunci)" + _OWN + r"{1,3}(?:\s*[:=]\s*|\s+)(?P<value>" + _MIXED + r"[^\s,;]{4,60})",
    r"(?<!unexpected )\b(?:token|api[ _-]?key|kunci api)" + _OWN + r"{0,3}(?:\s*[:=]\s*|\s+)(?P<value>" + _MIXED + r"[A-Za-z0-9._~+/=-]{8,400})",
    r"\b(?:session|sess|sesi|sid|phpsessid|jsessionid)(?:[ _-]?id)?\s*[:=]\s*(?P<value>" + _MIXED + r"[A-Za-z0-9._~+/=%-]{8,400})")]
ORDINARY = re.compile("(?i)" + ORDINARY)
# Names, lookups and placeholders are how careful code refers to a secret without containing one.
REFERENCE = re.compile(r"(?i)^(?:os\.|process\.|env[.(\[]|getenv|settings\.|config\.|self\.|this\.|request\.|req\.|"
                       r"\$\{?|%\(|\{\{?|<|\[|\(|none\b|null\b|undefined\b|true\b|false\b|str\b|string\b|bytes\b|"
                       r"field\(|required|optional|x{3,}|\*{3,}|\.{3}|changeme|your[_-]|example|placeholder|dummy)")
ENV_LINE = re.compile(r"^\s*(?:export\s+|set\s+)?[A-Z][A-Z0-9_]*=\S+\s*$")
CALL = re.compile(r"^[!&*=:@]{0,3}[\\$]?[A-Za-z_]\w*(?:(?:\.|\?\.|::|->|\\)\w+)*(?:[(\[.<{]|=?$)|^/(?:[\^(\[\\.]|[a-z]+/)"      # also /^.{8,}$/
                  r"|^:?(?:focus|first|last|nth|only|read|placeholder|-webkit|-moz|-ms)-[a-z-]+(?:[({]|$)")      # .password:focus-visible
# Quoted text that is no secret: settings of fetch, Laravel and HTML forms, the word itself, addresses inside the site, validation rules, Asian scripts.
HARMLESS = re.compile(r"(?i:same-origin|include|omit|hashed|users?|(?:(?:current|new)-)?pass(?:words?)?)|(?:/(?:[:{$\[]{0,2}[a-z]+(?:[A-Z][a-z]+|[._-][a-z]+)*[}\]]{0,2}|v\d))+/?"
                      r"|[a-z_]{2,20}(?::[\w,.]{1,30})?(?:\|[a-z_]{2,20}(?::[\w,.]{1,30})?){1,12}|.*[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af].*")
PLAIN_WORD = re.compile(r"[(\[{<*:%$!'\u201c\u2018-]{0,3}(?:[^\W\d_]{1,24}(?:[-'\u2019./&:_=]{1,2}[^\W\d_]{1,24}){0,4}|\d{1,3})[)\]}>*.,:;!?%='\u2026\u201d\u2019-]{0,4}|[-\u2013\u2014&/+|]")
APP_PASSWORD = re.compile(r"[a-z]{4}(?: [a-z]{4}){3}")      # Google shows app passwords like this.
COUNTED = re.compile(r"(?i)timeout|ttl|expir|lifetime|length|(?<!ad)min|max|rounds")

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
    r"(?P<any>(?:(?<![\w./-])(?<!\d:)|(?<=\b[Nn]o\.)|(?<=\b[Rr]ek\.))\+?\d(?:" + _GAP + r"\d){8,18}(?<!\d\d \d)(?![\w-]|[:/]\d))")))
# Staff need these numbers to find the order.
ORDERED = re.compile(r"(?i)\b(?:pesanan|order|invoice|faktur|resi|transaksi)(?:nya|ku)?[\s.:=#]{0,3}(?:(?:nomor|nomer|no|id)[\s.:=#]{0,3})?$")
LONG = re.compile(r"\b(?=[A-Za-z_-]{0,400}\d)(?=[\d_-]{0,400}[A-Za-z])[A-Za-z0-9_-]{32,400}\b")


def tidy(text, *, lines=True):
    """Normalise and drop invisible characters that can hide instructions."""
    text = CONTROL.sub("", unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")))
    if not lines:
        return " ".join(text.split())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(re.sub(r"[^\S\n]+", " ", line).rstrip() for line in text.split("\n"))).strip()


def _assigned(match):
    return not REFERENCE.match(match["value"]) and bool(match["quote"] or ORDINARY.match(match.string, match.start("value")))


def _harmless(text):
    """Quoted text that people read, such as a label or an error message."""
    parts = text.rstrip("\\").split()
    return bool(HARMLESS.fullmatch(text) or len(parts) > 1 and all(map(PLAIN_WORD.fullmatch, parts)) and not APP_PASSWORD.fullmatch(text))


def _suspicious(match, code):
    """An assignment in a file. Code and interface texts name passwords all the time without containing one."""
    value, quote, start = match["value"], match["quote"], match.start("value")
    if not _assigned(match):
        return False
    if quote:
        end = match.string.find(quote, start)
        return not _harmless(match.string[start:end if end >= 0 else start + 500])
    if value.isdigit() and COUNTED.search(match.string, match.start(), start):
        return False
    # In source, an unquoted name or call is a reference. In .env style text it is a value.
    return not (code and CALL.match(value))


def _literal(match):
    value, name = match["value"], match.groupdict().get("name")
    if REFERENCE.match(value) or _harmless(value):
        return False
    # errors.password || "Wajib" is a message. PASSWORD and process.env.JWT_SECRET name the setting itself.
    if name and not (re.search(r"\w{0,60}$", match.string[max(0, match.start("name") - 60):match.start("name")])[0] + name).isupper():
        return bool(re.search(r"[\d@#$%^&*+=/_~-]", value.rstrip(".,:;!?*\u2026")))
    return True


def secrets_in(text, *, code=True):
    """Line numbers that look like they contain a secret. Never returns the value."""
    hits = set()
    for number, line in enumerate(text.split("\n"), 1):
        line = line[:20000]
        source = code and not ENV_LINE.match(line)
        if (any(p.search(line) for p in TOKENS) or any(_suspicious(m, source) for m in ASSIGN.finditer(line))
                or any(_literal(m) for p in LITERALS for m in p.finditer(line))
                or any(not REFERENCE.match(m["value"]) and re.search(r"\d", m["value"]) for m in BEARER.finditer(line))):
            hits.add(number)
    for pattern in ACROSS if code else (*ACROSS, BELOW):
        for match in pattern.finditer(text):
            if _literal(match):
                hits.add(text.count("\n", 0, match.start("value")) + 1)
    return sorted(hits)


def _hide_numbers(text, mark):
    def hide(match):
        kept = match["any"] and match[0].isdigit() and ORDERED.search(match.string[max(0, match.start() - 40):match.start()])
        return match[0] if kept else mark(match)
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
    # Whole links next. Hiding only a password or token inside one would cut it, and the rest of the link would stay.
    text = URL.sub(hide("tautan"), text)
    for pattern in (BEARER, SHORT, SPOKEN, CASUAL, *OWN):
        text = pattern.sub(lambda m: m[0] if m["value"].startswith("[") else hide("rahasia")(m), text)
    text = ASSIGN.sub(lambda m: hide("rahasia")(m) if _assigned(m) else m[0], text)
    for pattern in (*LITERALS, *ACROSS, BELOW):
        text = pattern.sub(lambda m: hide("rahasia")(m) if _literal(m) else m[0], text)
    text = EMAIL.sub(hide("email"), text)
    text = _hide_numbers(text, hide("nomor"))
    text = LONG.sub(hide("rahasia"), text)
    return text, [k for k in MARK if k in kinds]


def only_masks(text):
    for value in MARK.values():
        text = text.replace(value, "")
    return not re.search(r"\w", text)


# What follows these names in an address is a key that opens something, unless it is a file of the site itself.
OPENS = re.compile(r"(?i)reset|reset-password|atur-sandi|invite|undangan|verify|verifikasi|magic|token|konfirmasi")
SCRIPT = re.compile(r"(?i).*\.(?:[cm]?[jt]sx?|vue|svelte|php|py|rb|css|html?)")


def clean_path(path):
    """Keep the route, drop queries and anything that may identify a person or record."""
    path = CONTROL.sub("", path).split("?")[0].split("#")[0][:500]
    parts, before = [], ""
    for part in path.split("/"):
        opens = OPENS.fullmatch(before) and len(part) >= 6 and re.search(r"[\dA-Z]", part) and not SCRIPT.fullmatch(part)
        before = part
        if (opens or len(part) > 24 or "=" in part or ";" in part or "@" in part or "%40" in part.lower() or re.fullmatch(r"\d+", part)
                or re.search(r"\d{4,}", part)
                or re.fullmatch(r"(?i)[0-9a-f]{8,}", part) and re.search(r"\d", part)
                or re.fullmatch(r"(?i)[a-z]{1,6}[-_](?=\w*\d)\w{3,}", part) and not re.fullmatch(r"(?i)v[-_]?\d{1,2}", part)):
            part = ":id"
        parts.append(part)
    return ("/".join(parts) or "/")[:300]
