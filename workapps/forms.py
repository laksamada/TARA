"""A committed request and its presentation have separate outcomes."""
import re
import secrets
import time

from tara.contracts import Profile, Denied, Finding, Target, require
from .confirmation import confirmed
from .review import reviewed
from .storage import connect

TOPICS = ("Panduan merek", "Materi presentasi", "Templat dokumen")
OLD, FIXED = "form-1.4", "form-1.5"
DEFECT = "form-1.4/confirmation-ticket-id"
PROFILE = Profile("forms", "Formulir internal", "Tim Aplikasi", "forms-3.0",
                  "A required document must be selected. After validation, the form is stored before "
                  "its confirmation is rendered. Never repeat a committed submission.",
                  frozenset({"Baca log", "Periksa hasil pengiriman", "Baca kode konfirmasi"}),
                  check="inspect_submission",
                  description="Aplikasi menyimpan pengajuan sebelum menampilkan halaman konfirmasi.")
LOOKUP = "SELECT state FROM submissions WHERE workspace = ? AND request_id = ?"
APPROVED = "ca86b95bfd95067f71f7c1ac4f29a73427da761c6dcbc5073d2f739de8b508f5"
CANDIDATE = "677beee00cc7de12163efd3b15832aca82111f9ce005d118a51dec0e34b454aa"
ERROR = "Halaman konfirmasi gagal dimuat."
MISSING = "Pilih dokumen yang ingin diajukan."


def confirmation(result):
    reference = result["ticket_id"]
    return f"Pengajuan {reference} tersimpan."


def excerpt():
    return reviewed(confirmation, "forms.py", APPROVED, 'result["ticket_id"]')


def render(release, record):
    if release == FIXED:
        return confirmed(record)
    if release == OLD:
        return confirmation(record)
    raise Denied()


def version(db, org):
    current = db.execute("SELECT release FROM form_releases WHERE org=?", (org,)).fetchone()
    if not current:
        raise Denied()
    return current[0]


def candidate_passes():
    reviewed(confirmed, "confirmation.py", CANDIDATE, 'result["request_id"]')
    for ref in ("A", "FM-16825", "FM-ABCD12EF34"):
        if render(FIXED, {"request_id": ref, "state": "SAVED"}) != f"Pengajuan {ref} tersimpan.":
            return False
    for ref, state in (("", "SAVED"), ("FM-ABC", "PENDING")):
        try:
            render(FIXED, {"request_id": ref, "state": state})
        except ValueError:
            continue
        return False
    return True


class Forms:
    def __init__(self, path, profile=PROFILE, clock=time.time):
        self.path, self.profile, self.clock = path, profile, clock
        with connect(path, write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS form_releases(
                org TEXT PRIMARY KEY, release TEXT, approval TEXT UNIQUE)""")
            db.execute("""CREATE TABLE IF NOT EXISTS submissions(
                workspace TEXT, request_id TEXT UNIQUE, topic TEXT, state TEXT,
                PRIMARY KEY(workspace,topic))""")
            db.execute("""CREATE TABLE IF NOT EXISTS confirmations(
                seq INTEGER PRIMARY KEY, workspace TEXT, request_id TEXT, code INTEGER, failure TEXT,
                release TEXT, at REAL)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_reference ON confirmations(workspace,request_id,seq)")

    def provision(self, target, now):
        with connect(self.path, write=True) as db:
            db.execute("INSERT OR IGNORE INTO form_releases(org,release) VALUES(?,?)", (target.org, OLD))

    def send(self, target: Target, topic):
        if topic and topic not in TOPICS:
            raise ValueError("Pilih dokumen yang tersedia.")
        space = target.user
        ref = "FM-" + secrets.token_hex(5).upper()
        with connect(self.path, write=True) as db:
            release = version(db, target.org)
            if not topic:
                db.execute("""INSERT INTO confirmations(workspace,request_id,code,failure,release,at)
                            VALUES(?,?,422,'REQUIRED_TOPIC',?,?)""", (space, ref, release, self.clock()))
                return 422, {"detail": MISSING, "reference": ref}
            db.execute("INSERT OR IGNORE INTO submissions VALUES(?,?,?,'SAVED')", (space, ref, topic))
            record = dict(db.execute("SELECT request_id,state FROM submissions WHERE workspace=? AND topic=?",
                                     (space, topic)).fetchone())
        try:
            detail, code, failure = render(release, record), 200, None
        except KeyError as exc:
            if exc.args != ("ticket_id",):
                raise
            detail, code, failure = ERROR, 500, "KeyError: ticket_id"
        with connect(self.path, write=True) as db:
            db.execute("INSERT INTO confirmations(workspace,request_id,code,failure,release,at) VALUES(?,?,?,?,?,?)",
                       (space, record["request_id"], code, failure, release, self.clock()))
        return code, {"detail": detail, "reference": record["request_id"]}

    def page(self, target):
        with connect(self.path) as db:
            latest = db.execute("""SELECT c.code,c.request_id,s.topic,s.state FROM confirmations c
                LEFT JOIN submissions s ON c.request_id=s.request_id AND c.workspace=s.workspace
                WHERE c.workspace=? ORDER BY c.seq DESC LIMIT 1""", (target.user,)).fetchone()
            release = version(db, target.org)
            error = detail = None
            if latest:
                if latest["code"] == 422:
                    error = MISSING
                elif latest["state"] == "SAVED":
                    try:
                        detail = render(release, dict(latest))
                    except KeyError:
                        error = ERROR
            return {"name": self.profile.name, "topic": latest["topic"] or "" if latest else "",
                    "reference": latest["request_id"] if latest else None, "release": release,
                    "error": error, "confirmation": detail}

    def started(self, target):
        with connect(self.path) as db:
            return bool(db.execute("SELECT 1 FROM confirmations WHERE workspace=?", (target.user,)).fetchone()
                        or db.execute("SELECT 1 FROM submissions WHERE workspace=?", (target.user,)).fetchone())

    def context(self, target):
        with connect(self.path) as db:
            if target.reference:
                if not db.execute("SELECT 1 FROM confirmations WHERE workspace=? AND request_id=?",
                                  (target.user, target.reference)).fetchone():
                    raise LookupError()
                return target.reference
            refs = db.execute("""SELECT DISTINCT request_id FROM confirmations
                                 WHERE workspace=? AND at>=? LIMIT 2""", (target.user, self.clock()-1800)).fetchall()
            return refs[0][0] if len(refs) == 1 else None

    def relevant(self, text):
        return bool(re.search(r"\b(kirim\w*|ngirim\w*|dikirim\w*|mengirim\w*|konfirmasi\w*|submit\w*|"
                              r"kukirim|confirmation|send|sending|sent|ajukan|pengajuan\w*|formulir\w*)\b", text)
                    and not re.search(r"\b(login|akses|tombol hilang|unggah|unduh|email|pdf|lampiran|403)\b", text))

    def diagnose(self, target, log):
        require(self.profile, "Baca log")
        if not target.reference:
            return Finding("UNCERTAIN", "Belum ada satu pengiriman yang dapat dicocokkan.")
        with connect(self.path) as db:
            args = (target.user, target.reference)
            event = db.execute("""SELECT code,failure,release,at FROM confirmations
                                WHERE workspace=? AND request_id=? ORDER BY seq DESC LIMIT 1""", args).fetchone()
            if not event or not 0 <= self.clock()-event["at"] <= 86400:
                return Finding("UNCERTAIN", "Bukti pengiriman sudah terlalu lama atau tidak ditemukan.")
            if event["code"] == 422 and event["failure"] == "REQUIRED_TOPIC":
                require(self.profile, "Periksa hasil pengiriman")
                if db.execute(LOOKUP, args).fetchone():
                    return Finding("UNCERTAIN", "Catatan validasi berbeda dengan hasil pengiriman.")
                log("log", "Dokumen belum dipilih", "Formulir meminta satu jenis dokumen. Belum ada pengajuan tersimpan.",
                    snippet="HTTP 422   REQUIRED_TOPIC")
                return Finding("EXPECTED", "Pilih dokumen yang ingin diajukan, lalu tekan Kirim. "
                               "Pengajuan tadi belum tersimpan. Tidak ada perubahan pada aplikasi.")
            if (event["code"] != 500 or event["failure"] != "KeyError: ticket_id"
                    or event["release"] != OLD or version(db, target.org) != OLD):
                return Finding("UNCERTAIN", "Belum ada bukti kegagalan konfirmasi pada rilis aktif.")
            log("log", "Konfirmasi gagal", "Halaman konfirmasi tidak muncul setelah tombol Kirim ditekan.",
                snippet="HTTP 500   confirmation\nKeyError: ticket_id")
            require(self.profile, "Periksa hasil pengiriman")
            row = db.execute(LOOKUP, args).fetchone()
            if not row or row["state"] != "SAVED":
                return Finding("UNCERTAIN", "Status pengiriman belum pasti. Jangan kirim ulang dulu.")
            log("query", "Pengajuan sudah tersimpan", "Pengajuan yang sama ditemukan dengan status SAVED. "
                "Tara tidak mengirimkannya lagi.", snippet=LOOKUP)
            require(self.profile, "Baca kode konfirmasi")
            location = excerpt()
            try:
                render(OLD, {"request_id": "TEST", "state": "SAVED"})
            except KeyError as exc:
                if exc.args != ("ticket_id",):
                    raise Denied() from None
            else:
                return Finding("UNCERTAIN", "Masalah konfirmasi belum bisa diulangi.")
            log("code", "Konfirmasi membaca kolom yang salah",
                "Layanan mengembalikan request_id. Tampilan meminta ticket_id. "
                "Uji fungsi konfirmasi mengulangi kesalahan tanpa mengirim formulir.", **location)
            line = f'{location["file"]} baris {location["highlight"]}'
            return Finding("DEFECT", "Pengajuanmu sudah tersimpan. Tidak perlu mengirim ulang. "
                           "Yang gagal adalah halaman konfirmasi.", DEFECT, (
                f"Uji fungsi konfirmasi pada rilis {OLD} dengan contoh hasil berisi request_id dan state.",
                "Nomor pengajuan seharusnya tampil. Konfirmasi justru gagal dengan KeyError pada ticket_id.",
                f"Periksa {line}. Gunakan request_id dari respons layanan untuk semua pengajuan.",
                "Uji ulang pengajuan tersimpan dan nomor baru. Jangan kirim ulang data asli.",
            ), ("HTTP 500 on confirmation", "SAVED", "KeyError on ticket_id", "reproduced with safe fixture"))
