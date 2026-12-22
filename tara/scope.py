"""Decide whether to open a software incident, without querying a connected app."""
import re
import unicodedata


class ScopeError(ValueError):
    def __init__(self, detail, *, clarification=False):
        super().__init__(detail)
        self.clarification = clarification


def clean(text):
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


REQUEST = re.compile(
    r"\b(?:(?:minta|butuh|tambah(?:kan)?|beri(?:kan)?|perlu|request|need|grant|add|buka(?:kan)?)"
    r"(?:\s+\w+){0,3}\s+(?:akses|access|role|izin|permission|fitur|feature|akun|account)"
    r"|(?:lupa|reset|atur ulang|ganti|forgot)\s+(?:my |the )?(?:password|kata sandi|sandi)"
    r"|password reset|pesan barang|buatkan (?:akun|fitur)|cara (?:meminta|minta) akses)\b")
BUSINESS = re.compile(
    r"\b(?:promo|penjualan\w*|omzet\w*|pendapatan\w*|keuntungan\w*|revenue|sales|kpi|roi|analisis|"
    r"strategi|conversion rate|target\w*|stock|stok\w*|ongkir\w*|ongkos|harga\w*|price|kurir\w*|"
    r"produk\w*|paket\w*|package|shipping|delivery|kapan (?:barang|pesanan|sampai)|refund|retur|diskon\w*|voucher\w*|pesanannya"
    r"|cuaca|ramalan|buatkan|berapa (?:jumlah|total)|why (?:did )?.{0,20}drop)\b")
GENERAL = re.compile(r"\b(?:cara|gimana cara|bagaimana cara|tutorial|how (?:to|can i|do i)|tolong buat|"
                     r"siapa|apa itu|di mana letak|mohon buat|please create)\b")
SOFTWARE = re.compile(
    r"\b(?:app\w*|aplikasi\w*|portal\w*|sistem\w*|web\w*|situs\w*|laman\w*|page|layar\w*|screen|"
    r"halaman\w*|menu\w*|tombol\w*|button|fitur\w*|fungsi\w*|dashboard\w*|dasbor\w*|link\w*|tautan\w*|"
    r"unduh\w*|diunduh\w*|download\w*|ekspor\w*|export\w*|impor\w*|csv|filter\w*|klik\w*|diklik|"
    r"search|pencarian\w*|sinkron\w*|disimpan|simpan|save|refresh|update|masuk|login\w*|log in|logout|"
    r"konfirmasi\w*|notifikasi\w*|form\w*|kirim\w*|ngirim\w*|submit\w*|pengajuan\w*|send|confirmation|"
    r"unggah\w*|upload\w*|server\w*|browser|checkout|dipencet|pencet|popup|kolom\w*|preview|otomatis)\b")
FAILURE = re.compile(
    r"\b(?:er+or\w*|bug\w*|gagal\w*|fail(?:s|ed|ing|ure)?|rusak|ngadat|bermasalah|berhenti|mati|"
    r"macet|lemot|lambat|lelet|lag|lamban|putih|blank|kosong|gelap|kacau|patah|ketutup|hilang|ngilang|menghilang|kepotong|"
    r"muter\w*|berputar|hang|loading|crash\w*|freeze\w*|membeku|melempar|timeout|time out|down|offline|"
    r"unavailable|broken|stuck|slow|unresponsive|expired|corrupt|berulang|duplikat|dobel|ditolak|"
    r"mentok|keluar sendiri|kembali terus|balik lagi|berubah sendiri|kelempar|nyangkut|tiba.tiba|"
    r"berantakan|tabrakan|menumpuk|melenceng|bergeser|kedip\w*|404|403|500|502|503|504|429|"
    r"(?:ngg?a+k?|ga+k?|tidak|tak|gak|engga?k|belum|ndak|gk|nggak|gak)\s*"
    r"(?:bisa|jalan|berfungsi|muncul|terbuka|kebuka|berhasil|masuk|keluar|merespon|merespons|respon|ada reaksi|"
    r"work\w*|nyala|tersimpan|terkirim|terunduh|bergerak|selesai|konek|terlihat|kebaca|jalan|kebuka|berubah)|"
    r"can['’]?t|cannot|couldn['’]?t|won['’]?t|doesn['’]?t|isn['’]?t|not (?:working|loading|responding|available|found|opening))\b")
EXPLICIT = re.compile(r"\b(?:er+or\w*|bug|timeout|crash\w*|hang|ngadat|loading terus|blank|layar putih|"
                      r"server down|http\s*[45]\d\d|gagal dimuat|tidak merespons|unresponsive|"
                      r"broken|gabisa dibuka|gak bisa dibuka|nggak bisa dibuka)\b")
STALE = re.compile(r"\b(?:masih (?:di |data |menampilkan |tampil |tanggal )*(?:yang )?(?:kemarin|kemaren|lama|"
                   r"tanggal|\d{1,2}|pekan lalu|minggu lalu)|ketinggalan|belum (?:di[ -]?)?(?:perbarui|update|terbaru|sinkron)|"
                   r"(?:tidak|nggak|ga|gak) (?:di[ -]?)?(?:update|sinkron|diperbarui)|stale|outdated|"
                   r"still (?:shows? |showing )?(?:old|yesterday)|not up[ -]?dat\w*|stopped updating)\b")
DISCREPANCY = re.compile(r"\b(?:angka\w*|jumlah\w*|beda|berbeda|selisih|salah|keliru|meleset|kurang|"
                        r"tidak sesuai|mismatch|discrepancy|wrong|different|numbers?|totals?)\b")
CONTEXT = re.compile(r"\b(?:gagal|gabisa|ga bisa|gak bisa|nggak bisa|tidak bisa|muter|macet|stuck|kosong|"
                     r"broken|rusak|mentok|ditolak|lemot|gagal terus|failed)\b")
NO_FAULT = re.compile(r"\b(?:tidak|gak|ga|nggak|tanpa|no|never)\s+(?:ada )?(?:er+or|gagal|bug|kendala|masalah)\b")
ASK = "Apa yang tidak berjalan di aplikasi? Ceritakan apa yang kamu lakukan dan apa yang muncul di layar."


def check(text, *, connected=False):
    text = clean(text)
    software = SOFTWARE.search(text)
    failure = FAILURE.search(text)
    if REQUEST.search(text) and not (EXPLICIT.search(text) or failure and software and not re.search(
            r"\b(?:minta|butuh|request|need|grant|tambahkan)\b", text)):
        raise ScopeError("Untuk permintaan akses atau fitur baru, hubungi pengelola aplikasi.")
    if (EXPLICIT.search(text) and not NO_FAULT.search(text)) or (software and STALE.search(text)):
        return
    if failure and software and not NO_FAULT.search(text):
        return
    if BUSINESS.search(text) or GENERAL.search(text) or REQUEST.search(text):
        raise ScopeError("Tara menangani gangguan aplikasi. Untuk pertanyaan ini, hubungi tim yang mengelola layanan tersebut.")
    if connected and CONTEXT.search(text) and not NO_FAULT.search(text):
        return
    if DISCREPANCY.search(text):
        raise ScopeError("Bagian aplikasi mana yang bermasalah? Misalnya, apakah tampilan tetap sama setelah diperbarui?",
                         clarification=True)
    raise ScopeError(ASK, clarification=True)
