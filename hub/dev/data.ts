// Fictional records for the stand-in API. Times are minutes before now.
import type {
  Audit, Citation, Handoff, Invite, Job, KitState, Member, Note, Project, ProblemStatus, Proposal, Role, Signals, TicketStatus, TimelineEvent,
} from "../src/api"

export const ago = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString()
export type Ticket = {
  id: string; project: string; message: string; status: TicketStatus; unread: boolean; page: string | null; problem: string | null
  test?: boolean; name: string | null; contact?: string; verified?: boolean; masked?: string[]; signals: Signals | null; reason?: string
  question?: { key: string; answer: string | null }; similar?: string; outcome?: string; created: number; timeline: TimelineEvent[]
}
export type Problem = {
  id: string; project: string; title: string; status: ProblemStatus; signature: string | null; traceback: string | null; regressions: number
  job: Job | null; started?: number; proposal: Proposal | null; history: Proposal[]; handoff: Handoff | null
  released: { at: string; version: string | null; by: string } | null; closed?: { at: string; by: string; reason: string }; timeline: TimelineEvent[]; staleOnApprove?: boolean
}
export type State = ReturnType<typeof build>

const STAFF = ["Rani Wijaya", "Bagas Pratama", "Sinta Lestari"]
const event = (minutes: number, kind: string, actor: string, text: string, open = false): TimelineEvent =>
  ({ at: ago(minutes), kind, actor, author: actor === "Tara" ? "tara" : STAFF.includes(actor) ? "team" : "reporter", text, public: open })
const signals = (page: string, error: string | null, stack: string | null, request?: [string, string, number]): Signals => ({
  page, title: "Pembayaran", browser: "Chrome 141 di Windows", viewport: "1366 x 768", locale: "id-ID", release: "2.4.0",
  errors: error ? [{ message: error, stack, at: ago(13) }] : [],
  requests: request ? [{ method: request[0], path: request[1], status: request[2], at: ago(13) }] : [],
})

const DIFF = `--- a/toko/ongkir.py
+++ b/toko/ongkir.py
@@ -38,11 +38,13 @@ def hitung_ongkir(keranjang, alamat):
     tarif = TARIF.get(alamat.provinsi)
     if tarif is None:
         raise AlamatTidakDidukung(alamat.provinsi)
-    berat = sum(barang.berat * barang.jumlah for barang in keranjang)
+    # Voucher tidak punya berat, jadi anggap nol gram.
+    berat = sum((barang.berat or 0) * barang.jumlah for barang in keranjang)
     kilo = max(1, math.ceil(berat / 1000))
-    return tarif * kilo
+    ongkir = tarif * kilo
+    return ongkir if berat else 0


 def rincian(keranjang, alamat):
     ongkir = hitung_ongkir(keranjang, alamat)
     return {"barang": len(keranjang), "ongkir": ongkir, "catatan": "Ongkos kirim dihitung dari berat total setelah dibulatkan ke atas per kilogram, sesuai tarif provinsi tujuan."}
--- a/toko/checkout.py
+++ b/toko/checkout.py
@@ -71,3 +71,3 @@ def total(pesanan):
     subtotal = sum(barang.harga * barang.jumlah for barang in pesanan.barang)
     ongkir = hitung_ongkir(pesanan.barang, pesanan.alamat)
-    return subtotal + ongkir - pesanan.potongan
+    return max(0, subtotal + ongkir - pesanan.potongan)
`
const LOGIN = `--- a/web/src/session.js
+++ b/web/src/session.js
@@ -12,4 +12,4 @@ export function restore(raw) {
   if (!raw) return null
   const saved = JSON.parse(raw)
-  return saved.user.name ? saved : null
+  return saved.user?.name ? saved : null
 }
`
const SHOP = `--- a/src/checkout.js
+++ b/src/checkout.js
@@ -21,4 +21,4 @@ export function total(cart) {
   let sum = 0
   for (const item of cart.items) sum += item.price * item.qty
-  return sum - cart.voucher.amount
+  return sum - (cart.voucher?.amount ?? 0)
 }
`
const cite = (path: string, line: number, signal: string, snippet: string): Citation => ({ path, line, signal, snippet })

function proposal(id: string, problem: string, diff: string, rest: Partial<Proposal>): Proposal {
  return {
    id, problem_id: problem, state: "ready", confidence: "medium", base_commit: "9f3c1a7be2d44f0a8b1c5e6d7f8091a2b3c4d5e6",
    branch: "main", diff, diff_hash: "h-" + id, files: [], citations: [], tests: [], files_read: [], summary: "", reason: "",
    model: "qwen4-coder", processor: "Modal melalui OpenRouter", scripted: false, created_at: ago(26), decided: null, ...rest,
  }
}
export const nextProposal = (problem: string) => proposal("PR-" + problem.slice(3, 9) + "NEW", problem, DIFF, ONGKIR)

const ONGKIR: Partial<Proposal> = {
  summary: "Keranjang yang berisi voucher membuat perhitungan ongkir gagal, karena voucher tidak punya berat. Halaman pembayaran lalu berhenti dengan error 500.",
  reason: "Permintaan POST /api/checkout gagal dengan TypeError di ongkir.py baris 41. Nilai barang.berat bernilai None untuk voucher, sehingga perkalian dengan jumlah gagal. Memperlakukan berat kosong sebagai nol menjaga hasil untuk barang biasa tetap sama.",
  files: [{ path: "toko/ongkir.py", added: 4, removed: 2, sensitive: false }, { path: "toko/checkout.py", added: 1, removed: 1, sensitive: true }],
  citations: [cite("toko/ongkir.py", 41, "POST /api/checkout 500", "    berat = sum(barang.berat * barang.jumlah for barang in keranjang)")],
  tests: ["Checkout keranjang yang hanya berisi voucher", "Checkout voucher bersama satu barang biasa", "Checkout tanpa voucher, pastikan ongkirnya tidak berubah"],
  files_read: ["toko/ongkir.py", "toko/checkout.py", "toko/model.py", "toko/api.py"],
}

function project(id: string, name: string, origin: string, rest: Partial<Project>): Project {
  const key = "pk_" + id.toLowerCase() + "Xn3vQ8rT"
  return {
    id, name, sample: false, status: "connected", unread: 0, open: 0, proposals: 0, last_report_at: null, origins: [origin], site_key: key,
    snippet: `<script src="http://127.0.0.1:8080/widget/v1.js" data-site="${key}" crossorigin async></script>`,
    report_url: "http://127.0.0.1:8080/r/" + key, contact: { id: "US-SINTA", name: "Sinta Lestari" }, ticket_cap: 200, budget_usd: .5,
    spent_today_usd: 0, code_access: "off", capture_errors: true, identity_enabled: false, alert_host: null, repo: null, created_at: ago(60_000), ...rest,
  }
}

const EXTENSION = "Error ini datang dari ekstensi di browsermu, bukan dari toko. Matikan ekstensinya, lalu coba lagi."

export function build() {
  const members: (Member & { password: string })[] = [
    { id: "US-RANI", name: "Rani Wijaya", email: "pemilik@contoh.test", role: "owner", projects: null, you: false, password: "contoh-uji-lokal" },
    { id: "US-BAGAS", name: "Bagas Pratama", email: "developer@contoh.test", role: "developer", projects: null, you: false, password: "contoh-uji-lokal" },
    { id: "US-SINTA", name: "Sinta Lestari", email: "petugas@contoh.test", role: "it", projects: ["PJ-MELATI", "PJ-PORTAL"], you: false, password: "contoh-uji-lokal" },
  ]
  const invites: Invite[] = [{ id: "IV-1", role: "it" as Role, projects: ["PJ-PORTAL"], expires_at: ago(-2400) }]
  const projects: Project[] = [
    project("PJ-MELATI", "Toko Melati", "https://tokomelati.test", {
      origins: ["https://tokomelati.test", "https://www.tokomelati.test"], code_access: "cloud", spent_today_usd: .14, alert_host: "hooks.slack.com",
      identity_enabled: true, repo: { kind: "github", name: "melati/toko-web", branch: "main", connected_at: ago(40_000) },
    }),
    project("PJ-PORTAL", "Portal Karyawan", "https://portal.nusantara.test", {}),
    project("PJ-KOPERASI", "Koperasi Harapan Jaya Sejahtera Cabang Bandung Selatan", "https://koperasi-harapan-jaya-sejahtera.test", { status: "waiting" }),
    project("PJ-ARSIP", "Arsip Lama", "http://arsip.nusantara.test:8443", { status: "disabled" }),
    project("PJ-CONTOH", "Toko contoh", "http://127.0.0.1:8080", {
      sample: true, status: "waiting", code_access: "cloud", repo: { kind: "sample", name: "toko-contoh", branch: "main", connected_at: ago(60_000) },
    }),
  ]
  const notes: Record<string, Note[]> = {
    "PJ-MELATI": [
      { id: "NT-1", title: "Isi keranjang berbeda di perangkat lain", body: "Keranjang disimpan di perangkat yang kamu pakai. Kalau pindah ke ponsel, pilih lagi barangnya di sana. Pesanan yang sudah dibayar tetap aman.", updated_at: ago(9000) },
      { id: "NT-2", title: "Pesanan belum bisa dilacak", body: "Nomor resi muncul paling lambat jam 8 malam di hari pengiriman. Kalau besok paginya belum ada, balas laporan ini.", updated_at: ago(20_000) },
    ],
    "PJ-PORTAL": [{ id: "NT-3", title: "Ganti kata sandi portal", body: "Buka Profil, lalu Keamanan. Kata sandi baru berlaku setelah kamu keluar dan masuk lagi.", updated_at: ago(3000) }],
  }

  const problems: Problem[] = [
    { id: "PB-ONGKIR", project: "PJ-MELATI", title: "Checkout gagal kalau keranjang berisi voucher", status: "proposed", signature: "POST /api/checkout 500", regressions: 0,
      traceback: "Traceback (most recent call last):\n  File \"/app/toko/api.py\", line 112, in checkout\n    return rincian(keranjang, alamat)\n  File \"/app/toko/ongkir.py\", line 41, in hitung_ongkir\n    berat = sum(barang.berat * barang.jumlah for barang in keranjang)\nTypeError: unsupported operand type(s) for *: 'NoneType' and 'int'",
      job: null, proposal: proposal("PR-ONGKIR", "PB-ONGKIR", DIFF, ONGKIR), history: [], handoff: null, released: null,
      timeline: [event(95, "problem", "Tara", "Masalah dicatat dari TK-VOUCHER1."), event(32, "analysing", "Bagas Pratama", "Pencarian penyebab di kode dimulai."), event(26, "proposed", "Tara", "Usulan perbaikan siap ditinjau.")] },
    { id: "PB-LOGIN", project: "PJ-MELATI", title: "Halaman akun kosong setelah masuk", status: "proposed", signature: "TypeError: Cannot read properties of undefined @ /assets/session.js", regressions: 1, traceback: null, staleOnApprove: true,
      job: null, history: [proposal("PR-OLD", "PB-LOGIN", LOGIN, { state: "rejected", summary: "Hapus sesi lama saat halaman dibuka", created_at: ago(6000) })], handoff: null, released: null,
      proposal: proposal("PR-LOGIN", "PB-LOGIN", LOGIN, {
        summary: "Sesi lama tidak punya data user, sehingga pembacaan nama gagal sebelum halaman tampil.", confidence: "high", reason: "Baris 14 membaca saved.user.name tanpa memeriksa saved.user.",
        files: [{ path: "web/src/session.js", added: 1, removed: 1, sensitive: true }], citations: [cite("web/src/session.js", 14, "Cannot read properties of undefined", "  return saved.user.name ? saved : null")],
        tests: ["Masuk dengan sesi lama yang tersimpan di browser"], files_read: ["web/src/session.js"], created_at: ago(300) }),
      timeline: [event(7000, "problem", "Tara", "Masalah dicatat dari TK-AKUN."), event(500, "reopened", "Tara", "Pelapor TK-AKUN menyatakan masih bermasalah.")] },
    { id: "PB-CARI", project: "PJ-MELATI", title: "Pencarian barang berhenti di huruf ketiga", status: "analysing", signature: "GET /api/cari 502", regressions: 0, traceback: null, started: Date.now() - 74_000,
      job: { id: "JB-CARI", kind: "analysis", state: "running", stage: "Memeriksa kode", started_at: ago(1.2), elapsed: 74, error: null }, proposal: null, history: [], handoff: null, released: null,
      timeline: [event(40, "problem", "Tara", "Masalah dicatat dari TK-CARI."), event(1.2, "analysing", "Rani Wijaya", "Pencarian penyebab di kode dimulai.")] },
    { id: "PB-GAMBAR", project: "PJ-MELATI", title: "Foto barang tidak muncul di Safari", status: "open", signature: "GET /img/:id 500", regressions: 0, traceback: null,
      job: { id: "JB-GAMBAR", kind: "analysis", state: "failed", stage: "Memeriksa kode", started_at: ago(130), elapsed: 48, error: "Model tidak bisa dihubungi. Coba lagi beberapa menit lagi." }, proposal: null, history: [], handoff: null, released: null,
      timeline: [event(200, "problem", "Tara", "Masalah dicatat dari TK-FOTO."), event(129, "failed", "Tara", "Pencarian penyebab gagal.")] },
    { id: "PB-STOK", project: "PJ-MELATI", title: "Jumlah stok berbeda dengan gudang", status: "open", signature: null, regressions: 0, traceback: null, job: null, proposal: null, history: [], released: null,
      handoff: { summary: "Stok di halaman dibaca dari cache yang diperbarui tiap 15 menit. Itu bisa menjelaskan selisih sementara, tetapi tidak ada bukti dari laporan ini yang memastikannya.",
        checked: ["Pembacaan stok di halaman barang", "Jadwal pembaruan cache"], files_read: ["toko/stok.py", "toko/cache.py"], citations: [cite("toko/cache.py", 22, "/barang/:id", "STOK_TTL = 15 * 60")], at: ago(400) },
      timeline: [event(900, "problem", "Bagas Pratama", "Masalah dicatat dari TK-STOK.")] },
    { id: "PB-CSV", project: "PJ-MELATI", title: "Unduhan laporan penjualan terpotong", status: "fixing", signature: "GET /laporan/unduh 500", regressions: 0, traceback: null, job: null, history: [], handoff: null, released: null,
      proposal: proposal("PR-CSV", "PB-CSV", SHOP, { state: "approved", summary: "Berkas ditutup sebelum baris terakhir ditulis.", reason: "Penulis CSV tidak di-flush.", files: [{ path: "src/checkout.js", added: 1, removed: 1, sensitive: false }], decided: { by: "Bagas Pratama", at: ago(50), reason: null } }),
      timeline: [event(1500, "problem", "Tara", "Masalah dicatat dari TK-CSV."), event(50, "fixing", "Bagas Pratama", "Usulan PR-CSV disetujui.")] },
    { id: "PB-EMAIL", project: "PJ-MELATI", title: "Email konfirmasi tidak terkirim", status: "released", signature: "POST /api/email 500", regressions: 0, traceback: null, job: null, proposal: null, history: [], handoff: null,
      released: { at: ago(700), version: "2.4.0", by: "Bagas Pratama" }, timeline: [event(700, "released", "Bagas Pratama", "Dirilis dalam versi 2.4.0.")] },
    { id: "PB-CUTI", project: "PJ-PORTAL", title: "Pengajuan cuti berhenti di langkah terakhir", status: "open", signature: "POST /cuti/kirim 500", regressions: 0, traceback: null, job: null, proposal: null, history: [], handoff: null, released: null,
      timeline: [event(220, "problem", "Sinta Lestari", "Masalah dicatat dari TK-CUTI.")] },
    { id: "PB-TUTUP", project: "PJ-MELATI", title: "Error dari ekstensi browser di halaman barang", status: "closed", signature: "Error: Extension context invalidated @ /inject.js", regressions: 0, traceback: null, job: null, proposal: null, history: [], handoff: null, released: null,
      closed: { at: ago(3000), by: "Bagas Pratama", reason: EXTENSION }, timeline: [event(3300, "problem", "Tara", "Masalah dicatat dari TK-EKSTENSI."), event(3000, "closed", "Bagas Pratama", EXTENSION)] },
    { id: "PB-LAGI", project: "PJ-MELATI", title: "Poin belanja tidak bertambah", status: "open", signature: "POST /api/poin 500", regressions: 1, traceback: null, job: null, proposal: null, history: [], handoff: null, released: null,
      timeline: [event(4000, "problem", "Tara", "Masalah dicatat dari TK-PASTI."), event(1000, "reopened", "Bagas Pratama", "Masih gagal di kasir cabang.")] },
    { id: "PB-CONTOH", project: "PJ-CONTOH", title: "Tombol bayar tidak merespons", status: "proposed", signature: "TypeError: Cannot read properties of null @ /checkout.js", regressions: 0, traceback: null, job: null, history: [], handoff: null, released: null,
      proposal: proposal("PR-CONTOH", "PB-CONTOH", SHOP, { scripted: true, model: "scripted", processor: "Jawaban contoh", summary: "Keranjang tanpa voucher membuat total gagal dihitung.", reason: "cart.voucher bernilai null.", files: [{ path: "src/checkout.js", added: 1, removed: 1, sensitive: false }],
        citations: [cite("src/checkout.js", 23, "Cannot read properties of null", "  return sum - cart.voucher.amount")], tests: ["Bayar tanpa voucher"], files_read: ["src/checkout.js"] }), timeline: [event(60, "problem", "Tara", "Masalah dicatat dari TK-CONTOH.")] },
  ]

  const long = "Dari tadi pagi saya mencoba mencetak slip gaji untuk bulan November tapi hasilnya selalu halaman putih. Sudah saya coba di komputer kantor dan di laptop rumah. "
    + "Rekan satu ruangan bisa mencetak, jadi mungkin cuma akun saya. Alamat halamannya panjang sekali: https://portal.nusantara.test/slip/cetak/2026/11/karyawan/versi-cetak-lengkap-dengan-lampiran-potongan-dan-tunjangan. "
    + "Ini juga muncul di layar: <img src=x onerror=alert(1)> dan **Error 0x80070005**. Mohon dibantu karena besok harus diserahkan ke bank."
  const stack = "TypeError: Cannot read properties of undefined (reading 'amount')\n    at total (/assets/checkout.js:23:27)\n    at submit (/assets/checkout.js:61:14)\n    at HTMLButtonElement.<anonymous> (/assets/checkout.js:88:5)"
  const tickets: Ticket[] = [
    { id: "TK-SLIP", project: "PJ-PORTAL", message: long, status: "it", unread: true, page: "/slip/cetak", problem: null, name: "Dewi Anggraini", contact: "d•••@nusantara.test", verified: true, masked: ["email", "nomor"], created: 6,
      signals: signals("/slip/cetak", null, null), reason: "Rekan lain bisa mencetak, jadi kemungkinan terkait akun atau perangkat. Tidak ada error yang tercatat.", timeline: [event(6, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-VOUCHER2", project: "PJ-MELATI", message: "Bayar pakai voucher muter terus, akhirnya tulisan gagal", status: "code", unread: true, page: "/checkout", problem: "PB-ONGKIR", name: null, created: 14,
      signals: signals("/checkout", "TypeError: Cannot read properties of undefined (reading 'amount')", stack, ["POST", "/api/checkout", 500]), reason: "Permintaan checkout gagal dengan status 500.", timeline: [event(14, "received", "Tara", "Laporan diterima."), event(13, "linked", "Tara", "Dihubungkan ke PB-ONGKIR.")] },
    { id: "TK-BARU", project: "PJ-MELATI", message: "Tombol ulasan kok hilang ya?", status: "received", unread: true, page: "/barang/:id", problem: null, name: "Yusuf", similar: "PB-TUTUP", created: .4, signals: signals("/barang/:id", null, null), timeline: [event(.4, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-TANYA", project: "PJ-PORTAL", message: "Nggak bisa absen", status: "question", unread: false, page: "/absen", problem: null, name: "Maya", created: 35, signals: signals("/absen", null, null), question: { key: "what_happened", answer: null }, timeline: [event(35, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-VOUCHER1", project: "PJ-MELATI", message: "Checkout error kalau ada voucher di keranjang", status: "code", unread: false, page: "/checkout", problem: "PB-ONGKIR", name: "Arif", verified: true, created: 96, signals: signals("/checkout", null, null, ["POST", "/api/checkout", 500]), timeline: [event(96, "received", "Tara", "Laporan diterima."), event(90, "reply", "Sinta Lestari", "Terima kasih. Untuk sementara, coba bayar tanpa voucher dulu ya.", true), event(82, "reply", "Arif", "Oke, tanpa voucher bisa.", true), event(80, "note", "Sinta Lestari", "Sudah saya coba di Edge, sama saja.")] },
    { id: "TK-CARI", project: "PJ-MELATI", message: "Cari barang cuma jalan dua huruf, huruf ketiga langsung kosong", status: "code", unread: false, page: "/cari", problem: "PB-CARI", name: null, created: 41, signals: signals("/cari", null, null, ["GET", "/api/cari", 502]), timeline: [event(41, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-FOTO", project: "PJ-MELATI", message: "Foto sepatu tidak muncul di iPhone", status: "code", unread: false, page: "/barang/:id", problem: "PB-GAMBAR", name: "Lia", created: 201, signals: signals("/barang/:id", null, null, ["GET", "/img/:id", 500]), timeline: [event(201, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-CUTI", project: "PJ-PORTAL", message: "Form cuti macet waktu klik kirim", status: "code", unread: false, page: "/cuti", problem: "PB-CUTI", name: "Hendra", created: 230, signals: signals("/cuti", null, null, ["POST", "/cuti/kirim", 500]), similar: "PB-CUTI", timeline: [event(230, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-AKUN", project: "PJ-MELATI", message: "Habis login layarnya putih, padahal kemarin sudah dibilang beres", status: "code", unread: false, page: "/akun", problem: "PB-LOGIN", name: "Tono", created: 7000, signals: signals("/akun", "TypeError: Cannot read properties of undefined (reading 'name')", stack), timeline: [event(7000, "received", "Tara", "Laporan diterima."), event(500, "still_broken", "Tono", "Masih bermasalah.", true)] },
    { id: "TK-STOK", project: "PJ-MELATI", message: "Stok di web 3 tapi di gudang kosong", status: "code", unread: false, page: "/barang/:id", problem: "PB-STOK", name: "Gudang Timur", created: 901, signals: null, timeline: [event(901, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-CSV", project: "PJ-MELATI", message: "Laporan penjualan yang diunduh berhenti di tanggal 17", status: "fixing", unread: false, page: "/laporan", problem: "PB-CSV", name: "Nina", created: 1501, signals: signals("/laporan", null, null, ["GET", "/laporan/unduh", 500]), timeline: [event(1501, "received", "Tara", "Laporan diterima.")] },
    { id: "TK-EMAIL", project: "PJ-MELATI", message: "Sudah bayar tapi tidak dapat email", status: "released", unread: false, page: "/pesanan", problem: "PB-EMAIL", name: "Rudi", created: 1800, signals: signals("/pesanan", null, null, ["POST", "/api/email", 500]), timeline: [event(1800, "received", "Tara", "Laporan diterima."), event(700, "released", "Bagas Pratama", "Perbaikan dirilis. Menunggu konfirmasi pelapor.", true)] },
    { id: "TK-LAMA", project: "PJ-MELATI", message: "Filter harga tidak jalan", status: "unconfirmed", unread: false, page: "/katalog", problem: null, name: null, created: 30_000, signals: null, timeline: [event(30_000, "received", "Tara", "Laporan diterima."), event(4000, "unconfirmed", "Tara", "Tidak ada konfirmasi selama 14 hari.", true)] },
    { id: "TK-PASTI", project: "PJ-MELATI", message: "Poin saya tidak bertambah setelah belanja", status: "verified", unread: false, page: "/poin", problem: "PB-LAGI", name: "Wulan", created: 4000, similar: "PB-STOK", signals: signals("/poin", null, null, ["POST", "/api/poin", 500]), timeline: [event(4000, "received", "Tara", "Laporan diterima."), event(2100, "released", "Bagas Pratama", "Perbaikan dirilis. Menunggu konfirmasi pelapor.", true), event(2000, "confirmed", "Wulan", "Pelapor memastikan sudah bisa.", true)] },
    { id: "TK-KERANJANG", project: "PJ-MELATI", message: "Keranjang saya di HP kok kosong", status: "explained", unread: false, page: "/keranjang", problem: null, name: "Fitri", created: 2600, signals: signals("/keranjang", null, null), outcome: "Keranjang disimpan di perangkat yang kamu pakai. Kalau pindah ke ponsel, pilih lagi barangnya di sana.", timeline: [event(2600, "received", "Tara", "Laporan diterima."), event(2599, "explained", "Tara", "Dijawab dengan catatan \"Isi keranjang berbeda di perangkat lain\".")] },
    { id: "TK-BERES", project: "PJ-PORTAL", message: "Tanggal lahir di profil mundur sehari", status: "verified", unread: false, page: "/profil", problem: null, name: "Sari", created: 9000, signals: null, timeline: [event(9000, "received", "Tara", "Laporan diterima."), event(5100, "reply", "Sari", "Data lama saya apa ikut dibetulkan?", true), event(5000, "confirmed", "Sari", "Pelapor memastikan sudah bisa.", true)] },
    { id: "TK-EKSTENSI", project: "PJ-MELATI", message: "Muncul tulisan error merah di halaman barang", status: "closed", unread: false, page: "/barang/:id", problem: "PB-TUTUP", name: "Yoga", created: 3301, signals: signals("/barang/:id", "Error: Extension context invalidated", null), outcome: EXTENSION, timeline: [event(3301, "received", "Tara", "Laporan diterima."), event(3000, "closed", "Bagas Pratama", EXTENSION, true)] },
    { id: "TK-UJI", project: "PJ-PORTAL", message: "Uji pemasangan Tara.", status: "received", unread: false, page: "/", problem: null, name: null, test: true, created: 14_000, signals: signals("/", null, null), timeline: [event(14_000, "received", "Tara", "Laporan uji diterima.")] },
    { id: "TK-TUTUP", project: "PJ-PORTAL", message: "tes tes 123", status: "closed", unread: false, page: "/", problem: null, name: null, test: true, created: 12_000, signals: null, outcome: "Laporan percobaan.", timeline: [event(12_000, "received", "Tara", "Laporan uji diterima."), event(11_990, "closed", "Sinta Lestari", "Laporan percobaan.", true)] },
    { id: "TK-CONTOH", project: "PJ-CONTOH", message: "Tombol bayar tidak bisa diklik", status: "code", unread: false, page: "/checkout", problem: "PB-CONTOH", name: "Contoh pelapor", test: true, created: 61, signals: signals("/checkout", "TypeError: Cannot read properties of null (reading 'amount')", stack), timeline: [event(61, "received", "Tara", "Laporan contoh.")] },
  ]
  for (let index = 1; index <= 58; index++) {
    tickets.push({ id: "TK-ARSIP" + index, project: "PJ-PORTAL", message: `Jadwal ruang rapat ${index} tidak bisa dibuka`, status: "verified", unread: false, page: "/ruang", problem: null, name: null, created: 15_000 + index * 30, signals: null, timeline: [event(15_000 + index * 30, "received", "Tara", "Laporan diterima.")] })
  }
  const audit: Audit[] = [
    { at: ago(26), actor: "Tara", action: "proposal.ready", target: "PR-ONGKIR", detail: "Usulan untuk PB-ONGKIR siap ditinjau." },
    { at: ago(50), actor: "Bagas Pratama", action: "proposal.approve", target: "PR-CSV", detail: "Usulan untuk PB-CSV disetujui. Sidik perubahan 4be1c09a77d2." },
    { at: ago(700), actor: "Bagas Pratama", action: "problem.release", target: "PB-EMAIL", detail: "Ditandai sudah dirilis dalam versi 2.4.0." },
    { at: ago(1600), actor: "Rani Wijaya", action: "project.code_access", target: "PJ-MELATI", detail: "Akses kode dinyalakan lewat model cloud." },
    { at: ago(1610), actor: "Rani Wijaya", action: "repo.connect", target: "PJ-MELATI", detail: "Repository melati/toko-web cabang main dihubungkan." },
  ]
  const kit: KitState = { model: "up", sites: [
    { id: "a", name: "Toko Melati", note: "Tombol Bayar gagal untuk belanja Rp200.000 ke atas.", url: "http://127.0.0.1:5101", running: true, snippet: "", repo: "toko", file: "toko/shipping.py", commit: "3f1c9ab", approved: null, installed: null },
    { id: "b", name: "Kantor Sejahtera", note: "Cuti tersimpan, tetapi buktinya gagal tampil untuk Ratna Dewi.", url: "http://127.0.0.1:5102", running: true, snippet: projects[0].snippet, repo: "kantor", file: "cuti/receipt.py", commit: "88d02e1", approved: "PR-CUTI", installed: null },
    { id: "c", name: "Salinan Toko Melati", note: "Alamat ini sengaja tidak didaftarkan di Tara.", url: "http://127.0.0.1:5103", running: true, snippet: "", repo: "toko", file: "toko/shipping.py", commit: "3f1c9ab", approved: null, installed: null },
  ] }
  return { members, invites, projects, notes, problems, tickets, audit, kit }
}
