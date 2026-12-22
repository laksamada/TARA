# Cara kerja Tara di Sela

Tara v2 membantu pembeli di [toko Sela](https://tara-production-8d7b1953.up.railway.app) melaporkan kendala dari halaman yang sedang dibuka. Untuk keluhan status pengiriman, Tara membandingkan catatan pesanan, salinan untuk tampilan dan riwayat yang diterima pembeli.

## 1. Alur pengguna

<!-- diagram -->

- **Buka pesanan** Pembeli memilih pesanan miliknya dan membuka Tanya Tara.
- **Kirim keluhan** Tara dapat meminta satu penjelasan jika gejala belum jelas.
- **Periksa status** Server memeriksa pemilik, bukti, usulan dan izin.
- **Selesai** Tara memperbarui salinan lama dan memeriksa ulang riwayat.
- **Tim toko** Petugas memeriksa kasus yang belum pasti atau di luar izin Tara.
- **Tim pengembang** Tara menyiapkan laporan jika halaman keliru walau salinan benar.

## Tiga contoh dari alur yang sama

| Kondisi | Keputusan server | Yang dilihat pembeli |
| --- | --- | --- |
| UC-01. Gejala belum jelas | Tara menanyakan bagian pesanan yang bermasalah. Balasan tetap terikat pada pesanan semula. | **Perlu jawabanmu**. Setelah satu balasan, kasus yang masih belum jelas masuk ke tim toko. |
| UC-02. Salinan tertinggal | Server menyalin versi yang diizinkan, lalu membaca ulang data dan riwayat pembeli. | **Selesai** hanya jika verifikasi berhasil. Tahap pengiriman muncul di riwayat. |
| UC-03. Tampilan keliru | Pemeriksaan kedua menguatkan bahwa halaman memakai tahap lama. Tara menyimpan laporan teknis. | **Perlu tim pengembang**. Pesanan tetap seperti semula sampai ada perbaikan. |

> Diagram ini berfokus pada keluhan status. Sela juga menerima laporan dari halaman lain. Tara dapat menjawab pertanyaan rutin dari katalog atau ketentuan toko, termasuk ongkos kirim, tanpa memanggil model.

<!-- page -->

# Dari pesan ke keputusan

## 2. Arsitektur layanan

Satu layanan FastAPI di Railway menyajikan hasil ekspor Next.js dan API pada alamat yang sama. Peramban mengirim pertanyaan melalui **POST /api/help**. Pekerja di server melanjutkan pemeriksaan meskipun pembeli menutup panel.

<!-- chain -->

- **Peramban** Kirim gejala, jenis halaman, acuan yang relevan dan ID permintaan.
- **API bantuan** Cocokkan sesi, asal permintaan, token CSRF dan kepemilikan.
- **Antrean lokal** Simpan percakapan. Pekerja mengambil satu kasus untuk diperiksa.
- **Toko dan model** Baca bukti toko. Bila perlu, minta usulan dari OpenRouter.
- **Aturan server** Periksa cakupan dan izin, lalu jalankan langkah yang sesuai.
- **Hasil** Simpan jawaban dan bukti. Pembeli dapat membuka riwayat.

## Data yang melintasi batas layanan

- **Sela ke model.** Server mengirim jenis halaman, potongan gejala yang lolos penyaringan, sinyal bukti dan penanda kelayakan teknis pembaruan. Server tidak menyertakan profil, nomor pesanan, kredensial atau riwayat transaksi.
- **Model ke Sela.** Pydantic memvalidasi tiga isian dengan pilihan terbatas, yaitu jenis masalah, langkah berikutnya dan alasan. Server menolak isian tambahan. Usulan yang bertentangan dengan bukti memerlukan tinjauan tim.
- **Sela ke Jira.** Jika integrasi aktif, pekerja terpisah mengirim ringkasan dan langkah reproduksi buatan server beserta label insiden. Pekerja tidak menyertakan percakapan atau detail pembeli dalam laporan Jira.

> Server menyamarkan pola sensitif dan menyaring kata sebelum menghubungi model. Penyaringan bisa kehilangan konteks atau melewatkan data pribadi. Gunakan identitas rekaan serta hindari data rahasia di dalam pesan.

<!-- page -->

# Batas tindakan dan bukti

## 2.1. Mengapa status bisa berbeda?

Setiap perubahan status pesanan menambah satu tahap riwayat. Versi sumber menunjukkan tahap terbaru yang tercatat. Salinan menyimpan versi untuk ditampilkan. Versi tampilan menentukan tahap yang benar-benar dikembalikan oleh API pesanan.

| Kondisi | Contoh versi sumber, salinan dan tampilan | Keputusan |
| --- | --- | --- |
| Sesuai | 2, 2, 2. Ketiganya menunjukkan tahap yang sama. | Jawab dengan status saat ini tanpa pembaruan. |
| Salinan tertinggal | 2, 1, 1. Salinan dan tampilan sama-sama belum mengikuti sumber. | Pertimbangkan pembaruan salinan setelah semua syarat terpenuhi. |
| Halaman keliru | 2, 2, 1. Salinan mengikuti sumber, tampilan memakai versi lama. | Periksa ulang gangguan yang dikenal sebelum menyiapkan laporan. |
| Bukti bertentangan | 2, 1, 2. Tampilan lebih baru dari salinan, atau urutan kejadian tidak sah. | Hentikan pembaruan. Minta pemeriksaan tim jika diagnosis tidak dapat dipastikan. |

## 2.2. Sebelum dan sesudah pembaruan

1. Server memeriksa hak pemilik, halaman detail, gejala dan usulan yang sesuai dengan bukti. Penolakan pembeli atau keluhan lain menggugurkan izin pembaruan.
2. Pekerja menyimpan kunci operasi lebih dahulu. Fungsi **resync** memeriksa ulang pemilik dan versi dalam transaksi. Hanya nomor versi pada salinan tampilan yang dapat diperbarui. Server mencatat bukti operasi yang sama.
3. Fungsi **verify** mencocokkan pesanan, kunci operasi, versi dan status. Server memastikan status terakhir serta panjang riwayat pembeli sesuai dengan sumber semula. Tampilan harus sudah sinkron.
4. Tara baru menandai **Selesai** setelah semua pemeriksaan lulus. Jika proses terhenti sesudah kunci disimpan, pekerja memeriksa bukti lama tanpa mengulang perubahan.

> Pengelola harus mengaktifkan WRITE_ENABLED untuk pembaruan Tara. Berkas STOP_WRITES di direktori data menghentikan pembaruan berikutnya. Kendali ini khusus pemulihan tampilan. Pembelian dan pengiriman laporan teknis memiliki jalur tersendiri.

<!-- page -->

# Tim toko dan pengembang

## 2.3. Tindak lanjut di luar percakapan

Pembeli memakai satu antarmuka toko. Sela tidak menyediakan menu untuk berganti peran. Tim toko meninjau laporan dari konsol privat. Tim operasional meneruskan rincian teknis kepada pengembang melalui Jira jika integrasi sudah aktif.

| Langkah | Jalur internal | Hasil dan batas kewenangan |
| --- | --- | --- |
| Tinjau percakapan | Jalankan **python -m shop.ops pending** lalu **show** dengan ID kasus. | Daftar memuat kasus yang perlu tinjauan. Rincian menyertakan pesan, alasan, bukti dan hasil pemeriksaan yang tersedia. |
| Jawab pembeli | Gunakan **answer** dengan ID kasus, kode petugas dan teks balasan. | Hanya percakapan berstatus review yang dapat dijawab. Pembeli melihat pesan tim di Riwayat. |
| Siapkan insiden | Pekerja bantuan mencocokkan bukti sebelum menyimpan laporan teknis. | Gangguan pada rilis dan bagian aplikasi yang sama dapat berbagi satu insiden terbuka. Percakapan antarakun tetap terpisah. |
| Verifikasi Jira | Perintah **check-jira** pada modul yang sama memeriksa kesiapan. | Pemeriksaan awal hanya membaca konfigurasi proyek dan izin. Petunjuk pengaktifan ada di docs/Jira.md. |

## Kapan nomor laporan ditampilkan?

Laporan teknis otomatis pada rilis ini terbatas pada pengiriman reguler dengan sumber **Dalam perjalanan**, salinan sesuai dan halaman masih **Belum dikirim**. Server membaca ulang bukti sebelum menyimpan laporan.

Saat konfigurasi Jira belum tersedia, antrean menyimpan laporan tanpa tujuan. Pengelola harus menyetujui setiap laporan lama untuk proyek yang dituju. Jika hasil permintaan ke Jira meragukan, pekerja mencari label insiden tanpa membuat tiket kedua.

Pembeli melihat nomor setelah Jira mengonfirmasi penerimaan dengan kunci yang sah. Jika pengembang menandai tiket selesai, Tara meminta pembeli mencoba kembali. Status Jira saja belum membuktikan halaman sudah pulih.

> Pada uji Railway 20 Desember 2026, Jira belum dikonfigurasi. Tara menyiapkan laporan untuk pengembang tanpa menyatakan tiket sudah diterima.

<!-- page -->

# Pilihan teknologi

## 3. Komponen dan pertimbangannya

| Komponen | Teknologi dan fungsi | Alasan pemilihan |
| --- | --- | --- |
| Antarmuka | Next.js, React dan TypeScript untuk toko serta panel Tara. | Halaman dan panel menggunakan konteks yang sama. Ekspor statis dapat dilayani langsung oleh FastAPI. |
| API dan pekerja | Python 3.12, FastAPI dan Pydantic untuk permintaan, validasi dan tindakan. | Server memeriksa aturan sebelum menjalankan prosedur terbatas. Pemeriksaan dapat berlanjut setelah panel ditutup. |
| Penyimpanan | SQLite pada volume data dengan transaksi dan penanda versi. | Cocok untuk satu layanan uji. Riwayat, bukti operasi dan antrean dapat diperiksa setelah proses dimulai ulang. |
| Penilaian AI | DeepSeek V4.1 Flash 1214 melalui OpenRouter. | Respons terstruktur membatasi pilihan langkah dan memudahkan pemeriksaan hasil. |
| Integrasi | HTTPX dan Jira Cloud REST API v3. | Pekerja memisahkan pengiriman laporan, pencarian bukti penerimaan dan pemeriksaan status. |
| Penyajian | Uvicorn di dalam kontainer Railway. | Toko dan API memakai satu alamat. Berkas aplikasi dan data yang perlu dipertahankan disimpan terpisah. |

## 3.1. Berkas yang perlu dipertahankan

| Berkas | Isi utama | Yang dapat diperiksa |
| --- | --- | --- |
| sela.db | Akun, sesi, katalog, pesanan dan salinan tampilan. | Kepemilikan, tahap pengiriman dan catatan pembaruan. |
| conversations.db | Percakapan, usulan model, hasil verifikasi dan insiden. | Alasan keputusan serta keterkaitan laporan dengan insiden teknis. |
| jira.db | Antrean, tujuan, kunci dan status tiket. | Apakah laporan masih menunggu atau sudah diterima. |
| usage.db | Pemakaian, biaya dan cadangan anggaran model. | Sisa anggaran dari pagu maksimal US$2,50 per lingkungan. |

> Model tidak memiliki akses untuk mengedit kode, menjalankan perintah sistem atau menerbitkan rilis. Pengembang memeriksa laporan, memperbaiki kode dan menguji perubahan di luar Tara.
