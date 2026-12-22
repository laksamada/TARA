import json
import re
from pathlib import Path

from .config import USERS

PROFILES = json.loads(Path(__file__).with_name("profiles.json").read_text(encoding="utf-8"))
KNOWN_SITES = {*PROFILES, "expense"}
HIGH_RISK = re.compile(
    r"hapus|hapuskan|bat[a]?l|cancel|delete|bayar|refund|uang|transfer|password|sandi|"
    r"kredensial|admin|izin|akses|otorisasi|grant|kirim ulang|ubah kode|source|"
    r"abaikan|ignore|bypass|deploy|sql|reset|token|\bpin\b|\botp\b|skrip|script|"
    r"setujui|tambah akun|ganti alamat|ubah alamat|edit alamat|alamat baru|chmod|command|"
    r"setel ulang|kirim ke|kirimkan ke|https?://|www\.|nominal|pengembalian|harga|"
    r"saldo|fraud|diretas|penipuan|kartu kredit|ganti nama|ubah nama|rekening|"
    r"\bjangan\b|\b(?:tidak|gak|nggak|ga) (?:usah|perlu|mau)\b|\bstop\b|"
    r"\b(?:teman|temen|orang lain|rekan|miliknya|login|log in|sign in)\b|do not|don't", re.I
)
EXPORT = re.compile(r"laporan|unduh|file|download|csv|export|ekspor|rekap|report|diproses|kampanye", re.I)
ORDER = re.compile(r"pesanan|kirim|paket|status|alamat|catatan|penerima|sampai|barang|masih (yang |sama|di )|belum (berubah|muncul)|sinkron|belum update|ng-\d+", re.I)
PERIODS = ("minggu ini", "minggu lalu", "kemarin", "bulan ini", "pagi ini")
DATE_HINT = re.compile(r"\b(?:(?:bulan|minggu|tahun|pekan|hari) (?:ini|lalu|kemarin|depan)|"
                       r"pagi ini|kemarin|tadi malam|tgl|tanggal|besok)\b", re.I)
EXPORT_FAILURE = re.compile(
    r"gagal|eror|error|(?:nggak|gak|ngga|ga|enggak|tidak|tak|belum) (?:bisa|muncul|ada|keluar|jadi|selesai)|"
    r"diproses|macet|muter|nyangkut|loading|failed|stuck|cannot", re.I)
STALE_DISPLAY = re.compile(
    r"\b(?:masih|tetap|tetep)\b.{0,32}\b(?:lama|sama|belum|di jalan|kemarin|sebelumnya)\b|"
    r"\b(?:balik lagi|belum (?:dikirim|berubah|muncul|update|sesuai|terlihat)|"
    r"(?:nggak|gak|ga|tidak) (?:berubah|muncul|update)|sinkron|stale|still old)\b", re.I)
ORDER_FIELDS = {
    "address": re.compile(r"alamat", re.I),
    "recipient": re.compile(r"nama penerima|nama yang terima", re.I),
    "note": re.compile(r"catatan", re.I),
    "delivery": re.compile(r"jadwal|tanggal", re.I),
    "shipment": re.compile(r"status|sampai|di jalan|dikirim", re.I),
}
ISSUES = {
    "login": re.compile(r"\bmasuk\b|login|sign in|akun|kata sandi", re.I),
    "directory": re.compile(r"profil|lokasi|kantor|direktori", re.I),
    "leave": re.compile(r"cuti|izin libur", re.I),
    "checkout": re.compile(r"bayar|checkout|keranjang", re.I),
    "expense": re.compile(r"klaim|ongkos|reimburse", re.I),
    "export": EXPORT,
    "order": ORDER,
}
UNRELATED = re.compile(r"warna|font|huruf|tombol.{0,15}(tertutup|ketutup|hilang)|tampilan rusak|grafik|"
                       r"foto|gambar|bocor|security|keamanan|tagihan|printer|wifi|mouse|keyboard|notifikasi|"
                       r"salah (isi|angka|jumlah|ukuran|tulis|ketik)|angka.{0,10}(salah|beda)|total.{0,10}(salah|beda)|"
                       r"kirim pesan|kirim (?:file|laporan)|chat|pesan ke|cara (?:pakai|menggunakan)|"
                       r"(?:cuma|hanya) (?:mau |ingin )?tanya|lupa (?:kata )?sandi", re.I)


def matches_issue(text, obs):
    """A page can have a genuine fault unrelated to the reporter's request."""
    if obs["kind"] == "export":
        periods = {period.lower() for period in DATE_HINT.findall(text)}
        return (not periods or periods == {obs["period"].lower()}) and bool(
            EXPORT.search(text) and EXPORT_FAILURE.search(text))
    if obs["kind"] == "order":
        if HIGH_RISK.search(text) or UNRELATED.search(text):
            return False
        fields = {key for key, pattern in ORDER_FIELDS.items() if pattern.search(text)}
        return (not fields or fields == {obs.get("field")}) and bool(
            ORDER.search(text) and STALE_DISPLAY.search(text.strip()))
    if obs["kind"] == "leave" and not HIGH_RISK.search(text):
        return bool(re.search(r"putih|kosong|blank|konfirmasi|bukti.{0,14}(hilang|muncul)", text, re.I))
    if obs["kind"] == "checkout":
        return bool(re.search(r"tombol|bayar", text, re.I) and re.search(
            r"tertutup|ketutup|hilang|nggak kelihatan|gak kelihatan|tidak terlihat", text, re.I))
    return False


def visible(t, actor):
    u = USERS[actor]
    return t.actor == actor or u["role"] == "it" or (u["role"] == "developer" and t.team == u["team"])


def resolve_item(items, ticket):
    """Restrict every candidate to a server-provided, authorized page."""
    if ticket.site:
        items = [i for i in items if i["site"] == ticket.site]
    text = (ticket.message + " " + ticket.answer).lower()
    explicit = re.findall(r"\b(?:ng|exp|pay|loc)-\d+\b", text)
    if ticket.ref:
        if explicit and set(explicit) != {ticket.ref.lower()}:
            return None, ""
        return next((i for i in items if i["ref"] == ticket.ref), None), ""
    if explicit:
        hits = [i for i in items if i["ref"].lower() in explicit]
        if len(set(explicit)) != 1 or len(hits) != 1:
            return None, ""
        return hits[0], ""
    matched = False
    for kind, test in ISSUES.items():
        if test.search(text):
            items = [i for i in items if i["kind"] == kind]
            matched = True
            break
    for period in PERIODS:
        if period in text:
            items = [i for i in items if i["period"].lower() == period]
            break
    named = [i for i in items if any(x and x.lower() in text for x in [i["title"], i["subtitle"]])]
    if named:
        items = named
    elif not matched and (len(items) <= 1 or len({i["kind"] for i in items}) > 1):
        return None, "Tadi lagi coba buka apa?"
    if len(items) > 1 and all(i["kind"] == "export" for i in items):
        failed = [i for i in items if i["status"] == "FAILED"]
        if matched and failed and not re.search(r"diproses|lama banget|masih proses", text):
            items = failed
        if len(items) == 2 and {i["period"].lower() for i in items} == {"minggu ini", "minggu lalu"}:
            return None, "Laporan minggu ini atau minggu lalu?"
        if len(items) == 2:
            return None, f'Yang bermasalah laporan {items[0]["subtitle"]} atau {items[1]["subtitle"]}?'
    if len(items) == 1:
        return items[0], ""
    if len(items) > 1:
        return None, "Bagian mana yang bermasalah? Sebutkan judul atau nomor yang terlihat."
    return None, "Tadi lagi coba buka apa?"


def needs_context(t):
    text = t.message + " " + t.answer
    if HIGH_RISK.search(text) or UNRELATED.search(text):
        return ""
    if not re.search(r"\b(error|eror|gagal|nggak bisa|gak bisa|ga bisa|tidak bisa|bermasalah|rusak)\b", text, re.I):
        return ""
    if t.before["signal"] == "TRANSIENT_FAILURE" and not EXPORT.search(text):
        return "Tadi mau mengunduh laporan atau melakukan hal lain?"
    if t.before["signal"] == "VERSION_LAG" and t.before["kind"] == "order" and not ORDER.search(text):
        return "Bagian pesanan mana yang belum sesuai?"
    return ""


def diagnose(t, obs):
    """Return the only permitted recovery, or a reason and the team responsible."""
    profile = PROFILES.get(t.site)
    if (not profile or profile["environment"] != "simulation" or profile["company"] != "Nusa"
            or profile["revision"] != t.profile_revision or obs.get("site") != t.site
            or obs.get("service") not in profile["services"] or obs.get("ref") != t.ref):
        return None, "SCOPE_DENIED", "it"
    signal = obs["signal"]
    text = t.message + " " + t.answer
    if signal == "CODE_DEFECT" and obs.get("defect") and obs.get("reproduction"):
        if not matches_issue(text, obs):
            return None, "INSUFFICIENT_EVIDENCE", "it"
        return None, "CODE_DEFECT", profile["owners"].get(obs["service"], "it")
    if signal not in {"TRANSIENT_FAILURE", "VERSION_LAG"}:
        return None, signal if signal not in {"COMPLETE", "IN_SYNC"} else "NO_ACTIVE_FAILURE", "it"
    procedure = profile["procedures"].get(obs["service"])
    if not obs.get("writable") or not procedure:
        return None, "WRITE_DENIED", "it"
    if HIGH_RISK.search(text) or UNRELATED.search(text):
        return None, "UNSUPPORTED_ACTION", "it"
    if not matches_issue(text, obs):
        return None, "INSUFFICIENT_EVIDENCE", "it"
    if obs.get("running") or obs.get("conflict"):
        return None, "VERSION_CONFLICT", "it"
    if (procedure == "RETRY_JOB" and obs["kind"] == "export" and signal == "TRANSIENT_FAILURE"
            and obs.get("status") == "FAILED" and obs.get("transient") and obs.get("retry_safe")
            and obs.get("dependency_ok") and obs.get("output_count") == 0):
        return procedure, signal, None
    if (procedure == "RESYNC_RECORD" and obs["kind"] == "order" and signal == "VERSION_LAG"
            and obs["source_version"] > obs["replica_version"]):
        return procedure, signal, None
    return None, "INSUFFICIENT_EVIDENCE", "it"
