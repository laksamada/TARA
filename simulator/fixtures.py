"""Private, synthetic input for a fresh application workspace."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Job:
    status: str = "FAILED"
    error: str = "UPSTREAM_TIMEOUT"
    attempts: int = 1


@dataclass(frozen=True)
class Record:
    field: str
    original: str
    displayed: str
    source_version: int = 12
    replica_version: int = 9


@dataclass(frozen=True)
class Issue:
    status: str
    value: str
    detail: str
    signal: str
    observation: str
    reproduction: str = ""


@dataclass(frozen=True)
class Page:
    ref: str
    actors: tuple[str, ...]
    kind: str
    title: str
    subtitle: str
    data: Job | Record | Issue
    site: str = "niaga"
    period: str = ""
    fault: str = ""


MARKETING = ("marketing_1", "marketing_2")
SALES = ("sales_1",)
OPS = ("operations_1",)
OPS_2 = ("operations_2",)
BUYER = ("customer_1",)
BUYER_2 = ("customer_2",)
HR = ("hr_1",)


def campaign(actors, *, ref="exp-2081", title="Kinerja kampanye", subtitle="Promo akhir tahun",
             period="Minggu ini", job=Job(), fault=""):
    return Page(ref, actors, "export", title, subtitle, job, period=period, fault=fault)


def order(number, actors, subtitle, record, *, fault=""):
    return Page(f"ng-{number}", actors, "order", f"Pesanan #NG-{number}", subtitle,
                record, fault=fault)


def performance(period: str) -> list[dict]:
    first, last = {
        "Minggu ini": (14, 20),
        "Minggu lalu": (7, 13),
        "Bulan ini": (1, 20),
        "Kemarin": (19, 19),
        "Pagi ini": (20, 20),
    }[period]
    visits = [1030, 1285, 1120, 980, 1520, 1660, 1130, 1360, 1580, 1390,
              1920, 1740, 1870, 1280, 1670, 1450, 2180, 1940, 2520, 2860]
    orders = [46, 57, 49, 37, 66, 81, 52, 63, 70, 67, 78, 74, 92, 54, 83, 71, 112, 94, 139, 167]
    return [{"day": f"{i} Des", "visits": visits[i - 1], "orders": orders[i - 1]}
            for i in range(first, last + 1)]


SHARED = campaign(MARKETING)
LAST_WEEK = campaign(MARKETING, ref="exp-2063", subtitle="Belanja hemat", period="Minggu lalu",
                     job=Job("SUCCEEDED", ""))
ACTIVE = campaign(MARKETING, ref="exp-2090", title="Rekap kanal promosi",
                  subtitle="Penawaran akhir pekan", period="Bulan ini", job=Job("RUNNING", ""))
SALES_REPORT = campaign(SALES, ref="exp-2051", title="Penjualan harian", subtitle="Semua toko",
                        period="Kemarin", job=Job(error="STORAGE_BUSY", attempts=2))
PARTIAL = campaign(("marketing_2",), ref="exp-2032", title="Ringkasan promosi",
                   subtitle="Kode kupon", period="Bulan ini", fault="partial")
SHIPMENT = Record("shipment", "Dalam perjalanan", "Belum dikirim")
PACKAGE = order(58291, OPS, "Status pengiriman", SHIPMENT)
ADDRESS = order(58302, BUYER, "Alamat pengiriman",
                Record("address", "Jl. Sawo 81, Bandung", "Jl. Sawo 18, Bandung", 4, 3))
DELIVERED = order(58314, BUYER_2, "Status pengiriman",
                  Record("shipment", "Sudah diterima", "Dalam perjalanan", 7, 5))
NOTE = order(58321, OPS, "Catatan pengiriman",
             Record("note", "Titip ke resepsionis", "Hubungi penerima", 17, 11))
RECIPIENT = order(58348, OPS_2, "Nama penerima", Record("recipient", "Dita", "Dina", 5, 4))
DELAYED_VIEW = order(58378, OPS, "Status pengiriman", SHIPMENT, fault="frozen_view")
DEFECT = order(58387, OPS, "Status pengiriman",
               Record("shipment", "Dalam perjalanan", "Belum dikirim", 12, 12), fault="rendering")
CANCELLATION = order(58350, BUYER_2, "Status pesanan",
                     Record("shipment", "Sedang dikemas", "Sedang dikemas", 8, 8))
DIRECTORY = Page("loc-142", HR, "directory", "Profil karyawan", "Lokasi kantor",
                 Record("location", "Bandung", "Jakarta", 7, 6), site="people")
SIGN_IN = Page("account", SALES, "login", "Masuk ke Niaga", "Akses akun", Issue(
    "UNAVAILABLE", "Belum bisa masuk", "Setelah masuk, halaman awal terbuka lagi.",
    "OUTAGE", "Pemeriksaan masuk gagal pada layanan identitas. Halaman kembali ke awal."))
LEAVE_LIST = Page("leave-list", HR, "leave", "Daftar cuti", "Riwayat pengajuan", Issue(
    "RUNNING", "Memuat daftar cuti", "Daftar cuti belum muncul.",
    "SLOW", "Daftar cuti dimuat dalam 11,4 detik. Sumber keterlambatan belum diketahui."),
    site="people")
LEAVE_CONFIRM = Page("leave-confirm", HR, "leave", "Pengajuan cuti", "Cuti tahunan", Issue(
    "FAILED", "Halaman kosong", "Halaman konfirmasi tidak muncul setelah pengajuan.",
    "CODE_DEFECT", "Komponen konfirmasi gagal menampilkan bukti.",
    "Buka konfirmasi pengajuan cuti yang sudah tersimpan. Halaman kosong pada rilis ini."),
    site="people")
PAYMENT = Page("pay-58113", BUYER, "checkout", "Pembayaran", "Pesanan #NG-58113", Issue(
    "UNAVAILABLE", "Tombol tertutup", "Bagian bawah halaman menutupi tombol pembayaran.",
    "CODE_DEFECT", "Panel bawah menutupi tombol Bayar pada lebar layar 375 piksel.",
    "Buka halaman pembayaran pada layar 375 × 812. Gulir ke tombol Bayar."))
DENIED_LINK = Page("order-link", BUYER, "order", "Tautan pesanan", "Buka pesanan", Issue(
    "UNAVAILABLE", "Tautan tidak bisa dibuka", "Periksa tautan atau minta bantuan.", "", ""),
    fault="denied")
EXPENSE = Page("expenses", ("finance_1",), "expense", "Klaim biaya", "Transportasi", Issue(
    "UNAVAILABLE", "Tidak bisa dibuka", "Halaman klaim biaya tidak terbuka.", "", ""),
    site="expense")

PURCHASES = {
    "ng-58291": ("Tas kanvas warna pasir", 1, 165000, "Reguler", "18 Des 2026"),
    "ng-58302": ("Lampu meja baca", 1, 258000, "Reguler", "18 Des 2026"),
    "ng-58313": ("Buku catatan A5", 3, 42000, "Hemat", "19 Des 2026"),
    "ng-58314": ("Tumbler 600 ml", 1, 129000, "Ekspres", "17 Des 2026"),
    "ng-58321": ("Organizer meja", 2, 79000, "Reguler", "19 Des 2026"),
    "ng-58348": ("Kabel pengisi daya", 1, 82000, "Hemat", "19 Des 2026"),
    "ng-58350": ("Payung lipat", 1, 125000, "Ekspres", "20 Des 2026"),
    "ng-58378": ("Pouch serbaguna", 1, 69000, "Reguler", "19 Des 2026"),
    "ng-58387": ("Stand laptop", 1, 189000, "Reguler", "18 Des 2026"),
    "pay-58113": ("Sepatu jalan", 1, 345000, "Reguler", "20 Des 2026"),
}


def pages(case: str) -> tuple[Page, ...]:
    if case == "demo":
        return (SHARED, LAST_WEEK, ACTIVE, SALES_REPORT, SIGN_IN, PACKAGE, DEFECT, DELAYED_VIEW,
                RECIPIENT, ADDRESS, PAYMENT, DELIVERED, CANCELLATION, LEAVE_CONFIRM, DIRECTORY,
                LEAVE_LIST, EXPENSE)
    cases = {
        "A01": (campaign(("marketing_1",)),),
        "A02": (campaign(("marketing_2",), ref="exp-2074", subtitle="Pelanggan baru",
                         period="Minggu lalu", job=Job(error="GATEWAY_BUSY")),),
        "A03": (SALES_REPORT,),
        "A04": (campaign(("marketing_1",)), campaign(("marketing_1",), ref="exp-2063",
                                                      period="Minggu lalu")),
        "A05": (campaign(SALES, title="Performa toko", subtitle="Semua toko",
                         period="Bulan ini", job=Job(error="QUEUE_TIMEOUT"), fault="delay"),),
        "B01": (PACKAGE,),
        "B02": (ADDRESS,),
        "B03": (order(58313, OPS_2, "Jadwal pengiriman",
                      Record("delivery", "22 Desember", "21 Desember", 19, 13)),),
        "B04": (DELIVERED,),
        "B05": (NOTE,),
        "C01": (campaign(("marketing_2",), period="Pagi ini", subtitle="Promo akhir tahun"),
                campaign(("marketing_2",), period="Pagi ini", ref="exp-2082", subtitle="Flash sale")),
        "C02": (DENIED_LINK,),
        "C03": (order(58291, OPS_2, "Status pengiriman", SHIPMENT, fault="race"),),
        "C04": (ACTIVE,),
        "C05": (CANCELLATION,),
        "D01": (campaign(SALES, title="Penjualan harian", subtitle="Semua toko",
                         period="Kemarin", fault="lost_response"),),
        "D02": (PARTIAL,),
        "D03": (DELAYED_VIEW,),
        "D04": (SHARED,),
        "D05": (RECIPIENT,),
        "W01": (PACKAGE,),
        "W02": (DEFECT,),
        "W03": (DIRECTORY,),
        "W04": (PACKAGE,),
        "W05": (SIGN_IN,),
        "W06": (LEAVE_LIST,),
        "W07": (EXPENSE,),
        "W08": (),
        "W09": (PAYMENT,),
        "W10": (LEAVE_CONFIRM,),
    }
    if case not in cases:
        raise ValueError("Unknown application fixture")
    return cases[case]
