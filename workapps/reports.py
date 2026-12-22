"""A weekly reporting application. Export availability is computed from real CSV bytes."""
import csv
import hashlib
import io
import json
import re
from datetime import datetime, timezone

from tara.contracts import Denied, Finding, Profile, require
from .review import reviewed
from .storage import connect
from .writers import plain_csv, quoted_csv

OLD, FIXED = "csv-2.1", "csv-2.2"
OLD_HASH = "37e3c65cd266db54dd4fc6d19669540351a699755ebaf2fe7012788aefe06e92"
FIX_HASH = "1cbf43355ef4e246f7c47b8e9dae3d25ab5714ac16b1a618575a64d7766402bf"
DEFECT = "csv-2.1/unquoted-fields"
OP = "ACTIVATE_REVIEWED_CSV_22"
READS = {"Baca log ekspor", "Baca kode CSV", "Uji ekspor"}
CHANGE = {"Aktifkan csv-2.2", "Uji regresi CSV"}
PROFILE = Profile(
    "reports", "Laporan mingguan", "Tim Data", "reports-3.0",
    "The CSV must round-trip every field. A reviewed writer can be activated for this workspace "
    "only when a serialization defect is reproduced and regression tests pass.",
    frozenset(READS | CHANGE), "inspect_csv", OP, frozenset(READS | CHANGE),
    "Versi csv-2.2 telah ditinjau dan lulus pemeriksaan awal.",
    "Unduhan sudah berfungsi. Nama kampanye dengan tanda baca tetap terbaca utuh di laporan berikutnya.",
    "Laporan mingguan diekspor ke CSV untuk seluruh tim di ruang kerja ini.",
    "Semua ekspor baru di ruang kerja ini memakai csv-2.2. Data sumber tidak diubah.",
)
TITLE = "Kinerja kampanye"
HEADER = ["Kampanye", "Kunjungan", "Pendaftaran"]
SAMPLES = ("Utara", "Pagi, Sore", 'Tim "Inti"', "Jawa\nBali", "São Paulo, 東京", "A,\r\n\"B\"")


class PeriodChanged(Exception):
    pass


def check_period(current, expected):
    if expected is not None and current["period"] != expected:
        raise PeriodChanged("Periode laporan sudah berubah. Periksa periode terbaru lalu coba lagi.")


def records(period):
    campaigns = ("Mitra", "Jakarta, Bandung", 'Kelas "Dasar"', "Langganan", "Komunitas", "Pameran", "Siaran")
    return [[f"{name} {period:02}", str(504 + (period*137+i*31) % 839), str(19 + (period*13+i*5) % 81)]
            for i, name in enumerate(campaigns)]


def render(release, rows):
    if release == OLD:
        return plain_csv([HEADER, *rows])
    if release == FIXED:
        return quoted_csv([HEADER, *rows])
    raise Denied()


def parse(payload):
    return list(csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True))


def valid_rows(rows):
    return bool(rows) and all(isinstance(row, list) and len(row) == len(HEADER)
                              and all(isinstance(v, str) for v in row) and row[0].strip()
                              and all(v.isdecimal() for v in row[1:]) for row in rows)


def matches(payload, rows):
    try:
        return valid_rows(rows) and parse(payload) == [HEADER, *rows]
    except (UnicodeError, csv.Error):
        return False


def export(release, rows):
    if not valid_rows(rows):
        raise FileNotFoundError("CSV_SCHEMA_MISMATCH")
    payload = render(release, rows)
    if not matches(payload, rows):
        raise FileNotFoundError("CSV_ROW_MISMATCH")
    return payload


def regressions(release):
    for name in SAMPLES:
        sample = [[name, "109", "42"]]
        if not matches(render(release, sample), sample):
            return False
    return True


def approved_sources():
    old = reviewed(plain_csv, "writers.py", OLD_HASH, '",".join(row)')
    reviewed(quoted_csv, "writers.py", FIX_HASH, "writer.writerows(rows)")
    return old


def snapshot(db, org):
    current = db.execute("SELECT * FROM reports WHERE org=?", (org,)).fetchone()
    if not current:
        raise Denied()
    return current, json.loads(current["data"])


def context_key(current, writer):
    data_id = hashlib.sha256(current["data"].encode()).hexdigest()
    return f'{writer}/{current["period"]}/{data_id}'


# Public, synthetic examples. Never log an application's row or forward it to a model.
EXAMPLES = {
    ",": ("Jakarta, Bandung", "Koma memecah nama kampanye",
          "Satu nama yang berisi koma terbaca sebagai dua kolom.", "koma"),
    "\n": ("Utara\nSelatan", "Nama terpotong di tengah baris",
           "Baris baru di dalam satu nama terbaca sebagai awal catatan lain.", "baris baru"),
    '"': ('"Tim"', "Tanda petik hilang",
          "Tanda petik di awal nama terbaca sebagai pembatas teks.", "tanda petik di awal"),
}


def reproduce(rows):
    """Find a failing field, remove its CSV syntax as a control, then test the candidate."""
    if not valid_rows(rows):
        return None
    if matches(render(OLD, rows), rows) or not matches(render(FIXED, rows), rows):
        return None
    for row in rows:
        if matches(render(OLD, [row]), [row]):
            continue
        name = row[0]
        control = [[re.sub(r'[,"\r\n]', 'x', name), *row[1:]]]
        if not matches(render(OLD, control), control):
            return None
        for char in EXAMPLES:
            if char not in name.replace("\r", "\n"):
                continue
            # Isolate one trigger, even if a single name contains several.
            isolated = [[re.sub(r'[,"\r\n]', lambda m: m[0] if m[0] == char else "x",
                                name.replace("\r", "\n")), *row[1:]]]
            if not matches(render(OLD, isolated), isolated):
                return char
    return None


def example(release, name):
    sample = [[name, "109", "42"]]
    line = render(release, sample).decode("utf-8-sig").split("\r\n", 1)[1].removesuffix("\r\n")
    return release + "   " + line.replace("\n", r"\n")


class Reports:
    def __init__(self, path, profile=PROFILE):
        self.path, self.profile = path, profile
        with connect(path, write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS reports(
                org TEXT PRIMARY KEY, writer TEXT, period INTEGER, data TEXT, updated TEXT,
                operation TEXT UNIQUE, changed TEXT)""")

    def provision(self, target, now):
        with connect(self.path, write=True) as db:
            created = datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds")
            db.execute("""INSERT OR IGNORE INTO reports(org,writer,period,data,updated)
                          VALUES(?,?,?,?,?)""", (target.org, OLD, 1, json.dumps(records(1)), created))

    def started(self, target):
        with connect(self.path) as db:
            row, _ = snapshot(db, target.org)
            return row["period"] > 1 or bool(row["operation"])

    def context(self, target):
        if "Baca log ekspor" not in self.profile.permissions:
            return None
        with connect(self.path) as db:
            current, _ = snapshot(db, target.org)
            return context_key(current, current["writer"])

    def generate(self, target, *, expected=None, entry=None):
        with connect(self.path, write=True) as db:
            current, _ = snapshot(db, target.org)
            check_period(current, expected)
            period = current["period"]+1
            rows = [entry] if entry is not None else records(period)
            db.execute("UPDATE reports SET period=?,data=?,updated=? WHERE org=?",
                       (period, json.dumps(rows), datetime.now(timezone.utc).isoformat(), target.org))
            return self._page(db, target.org)

    def page(self, target):
        with connect(self.path) as db:
            return self._page(db, target.org)

    def _page(self, db, org):
        current, rows = snapshot(db, org)
        try:
            export(current["writer"], rows)
            state = "ready"
        except FileNotFoundError:
            state = "failed"
        return {"name": self.profile.name, "title": TITLE, "status": state, "release": current["writer"],
                "period": current["period"], "updated_at": current["updated"], "rows": len(rows), "source": rows}

    def file(self, target, *, expected=None):
        with connect(self.path) as db:
            current, rows = snapshot(db, target.org)
            check_period(current, expected)
            return export(current["writer"], rows)

    def relevant(self, text):
        return bool(re.search(r"\b(unduh\w*|diunduh\w*|download\w*|didownload|file\w*|berkas\w*|ekspor\w*|export\w*|csv)\b", text)
                    and re.search(r"\b(gagal|macet|gabisa|gak|tidak|ngga?k?|ga|enggak|nggak|muter|error|eror|"
                                  r"kosong|hilang|berhenti|belum|failed|fails?|broken|can['’]?t|stuck|rusak|"
                                  r"won['’]?t|couldn['’]?t|cannot|missing|corrupt|meleset|pecah)\b", text)
                    and not re.search(r"\b(angka\w*|warna|alamat|akses|uang|data salah|ganda|pembayaran|"
                                      r"refund|harga|password|jumlah\w*|izin|permission|wrong|bukan file|"
                                      r"tombol\w* (?:hilang|tertutup)|ditolak|forbidden|403|404|browser|pdf)\b", text))

    def diagnose(self, target, log):
        require(self.profile, "Baca log ekspor")
        require(self.profile, "Uji ekspor")
        with connect(self.path) as db:
            current, rows = snapshot(db, target.org)
        try:
            export(current["writer"], rows)
        except FileNotFoundError:
            if not valid_rows(rows):
                log("log", "Data sumber tidak sesuai", "Kolom atau isi baris perlu diperiksa.",
                    snippet=f'{current["writer"]}   CSV_SCHEMA_MISMATCH')
                return Finding("UNCERTAIN", "Struktur data sumber berbeda dari format laporan.")
            log("log", "Ekspor gagal", "Berkas ditahan karena isinya berbeda dari sumber.",
                snippet=f"{current['writer']}   CSV_ROW_MISMATCH")
        else:
            if (current["writer"] == FIXED and current["operation"]
                    and target.reference == context_key(current, OLD)
                    and not matches(render(OLD, rows), rows)):
                return Finding("PREVIOUS_FIX", "Cek hasil perbaikan bersama.", DEFECT)
            return Finding("UNCERTAIN", "Berkas saat ini dapat dibuka. Kendala unduhanmu masih perlu diperiksa.")
        if (current["writer"] != OLD or target.reference != context_key(current, OLD)):
            return Finding("UNCERTAIN", "Versi atau isi laporan sudah berubah.")
        require(self.profile, "Baca kode CSV")
        location = approved_sources()
        trigger = reproduce(rows)
        if not trigger or not regressions(FIXED):
            return Finding("UNCERTAIN", "Uji pembanding belum memastikan perbaikannya.")
        name, title, cause, token = EXAMPLES[trigger]
        log("code", title, "Penulis CSV menyambung kolom tanpa mengapit teks. " + cause, **location)
        log("verify", "Bug berhasil diulang", f"Pada data uji, teks terbaca utuh tanpa {token}. Dengan {token}, isi berubah. "
            "Versi perbaikan mempertahankan seluruh isi pada enam variasi teks.",
            snippet=example(OLD, name) + "\n" + example(FIXED, name))
        return Finding("PATCH_AVAILABLE", "Penulisan teks ke CSV keliru.", DEFECT, (
            f"Buat laporan dengan nama kampanye yang mengandung {token}.",
            f"Ekspor pada {OLD}. {cause} Bandingkan dengan teks tanpa {token}.",
            f'Periksa {location["file"]} baris {location["highlight"]}. Gunakan penulis CSV standar.',
            "Uji petik, koma, baris baru dan laporan berikutnya sebelum menutup masalah.",
        ), ("CSV_ROW_MISMATCH", "unquoted fields reproduced", "reviewed writer passed six variants"))

    def apply(self, target, fingerprint, key):
        if (self.profile.operation != OP or not (CHANGE | READS) <= self.profile.permissions
                or fingerprint != DEFECT):
            raise Denied()
        with connect(self.path, write=True) as db:
            current, rows = snapshot(db, target.org)
            if current["operation"] == key and current["writer"] == FIXED:
                return
            approved_sources()
            if (current["writer"] != OLD or current["operation"] or target.reference != context_key(current, OLD)
                    or not reproduce(rows) or not regressions(FIXED)):
                raise Denied()
            db.execute("UPDATE reports SET writer=?,operation=?,changed=? WHERE org=? AND writer=? AND operation IS NULL",
                       (FIXED, key, datetime.now(timezone.utc).isoformat(), target.org, OLD))
            saved, untouched = snapshot(db, target.org)
            if untouched != rows or saved["operation"] != key or not matches(export(saved["writer"], rows), rows):
                raise Denied()

    def verify(self, target, key):
        require(self.profile, "Uji regresi CSV")
        require(self.profile, "Uji ekspor")
        approved_sources()
        with connect(self.path) as db:
            current, rows = snapshot(db, target.org)
        if (current["operation"] != key or current["writer"] != FIXED
                or target.reference != context_key(current, OLD)):
            return False, "Aktivasi versi belum dapat dikonfirmasi."
        try:
            same = matches(self.file(target), rows)
            new = records(current["period"]+1)
            fresh = new != rows and matches(export(current["writer"], new), new)
        except FileNotFoundError:
            return False, "Berkas gagal dibuka setelah perbaikan."
        if not (same and fresh and regressions(current["writer"])):
            return False, "Isi laporan atau uji regresi belum sesuai."
        return True, (f"{len(rows)} baris cocok dengan sumber. Laporan baru dengan data berbeda juga cocok. "
                      f"{len(SAMPLES)} uji regresi lulus pada {current['writer']}.")
