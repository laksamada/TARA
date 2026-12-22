# Pemeriksaan portal Tara

Pada 20 Desember 2026, Playwright menjalankan Chromium 149 di Windows terhadap hasil build Vite yang disajikan FastAPI di `/tara/`. Basis data dibuat di direktori sementara. Layanan proyek, penyimpanan tiket, pemeriksaan kode dan pengunduhan CSV berjalan lokal. Model menggunakan mode `mock`. Pengujian ini tidak memanggil OpenRouter, Jira, atau layanan produksi.

Jalankan dari direktori proyek dengan dependensi Python, Playwright serta Chromium yang sudah terpasang. Baris pengaturan lokasi peramban mengikuti lingkungan lokal proyek.

```powershell
npm.cmd --prefix portal ci
npm.cmd --prefix portal run build
if (Test-Path -LiteralPath .local\browsers) { $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.local\browsers" }
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -B -m portal.check_ui
```

Build menjalankan TypeScript dalam mode ketat. Skrip uji menjalankan server sementara di alamat lokal, menyimpan tangkapan layar dalam `portal/.local/` dan mematikan server ketika selesai. Hasil uji di bawah memakai `dist/index.html` dengan SHA-256 `2478B8F805ED9F43F2AAE2B1A536866B502FDE54AC38E0E8438E1ADE0BE634CA`.

## Hasil uji browser

| Alur | Hasil | Bukti |
| --- | --- | --- |
| Formulir | PASS | Dua tab menghasilkan referensi berbeda. Setelah halaman dimuat ulang, laporan dari tab pertama masih membawa referensi awal. Tara menjelaskan dokumen yang belum dipilih tanpa melakukan perubahan. |
| Alih tugas | PASS | Untuk pengajuan yang tersimpan tetapi konfirmasinya gagal, pengguna melihat kueri, hasil pemeriksaan, berkas, nomor baris, sorotan kode, dan langkah untuk tim pengembang. |
| Perbaikan formulir | PASS | Uji memanggil operasi pengembang hanya pada basis data sementara. Tiket mencatat persetujuan dan hasil verifikasi. Formulir menampilkan konfirmasi lama serta menerima pengajuan dokumen berbeda dengan referensi baru. |
| Perbaikan CSV | PASS | Setelah perbaikan terverifikasi, uji mengunduh dua periode berbeda. Pembaca CSV dalam mode ketat menemukan tiga kolom di setiap baris. Nama kampanye yang memuat koma dan tanda petik tetap utuh. |
| Data kampanye | PASS | Formulir menolak jumlah pendaftaran yang melebihi kunjungan. Periode ketiga menerima satu nama dengan koma, tanda petik dan baris baru. CSV dan tabel sumber memuat satu baris yang sama dan rekan dapat melihatnya. |
| Batas laporan | PASS | Permintaan analisis bisnis dan gejala yang belum jelas mendapat panduan sambil mempertahankan teks masukan. Gangguan masuk pada aplikasi lain diteruskan ke IT. |
| Koneksi terputus | PASS | Uji memutus respons setelah server menerima laporan. Pengiriman ulang memakai isi dan ID permintaan yang sama. Daftar tiket hanya memuat satu tiket untuk laporan itu. |
| Undangan | PASS | Rekan mendapatkan aplikasi dan periode laporan yang sama dengan kotak masuk pribadi. Kode sekali pakai ditolak saat digunakan kembali. Peramban dengan tiket yang sudah ada mempertahankan ruang semula. Uji menggantikan clipboard sistem dengan penampung lokal. |
| Aksesibilitas | PASS | axe-core 4.14.1 tidak melaporkan pelanggaran pada 20 tampilan untuk aturan otomatis WCAG A/AA yang diuji dan praktik umum. Perubahan preferensi pengurangan gerak menghentikan gerakan maskot dan mengaktifkannya kembali. |

Uji tambahan selama pengembangan memeriksa tujuh halaman pada 22 lebar antara 320 dan 1.920 piksel, termasuk laporan panjang. Uji juga mencakup salin manual saat izin clipboard dibatasi, penolakan undangan saat peramban sudah memiliki pengajuan, koneksi terputus saat membuka sesi dan navigasi dengan papan ketik. Hasil ini terbatas pada Chromium. Pemindaian otomatis belum mencakup pembaca layar fisik atau seluruh kriteria aksesibilitas.

## Pemeriksaan Anti Slop

### Persyaratan utama

| Aturan | Hasil | Bukti |
| --- | --- | --- |
| R-02 | PASS | Pencarian di `src/` tidak menemukan tanda pisah panjang. |
| R-03 | PASS | Ketujuh halaman tetap selebar area tampilan, termasuk di sekitar batas navigasi 850 piksel. |
| R-17 | PASS | Durasi memakai waktu server dan jam peramban selama proses berjalan. Periode memakai respons aplikasi. |
| R-18 | PASS | Kotak masuk pertama kosong. Portal tidak menampilkan testimoni. |
| R-23 | PASS | Tara memakai gambar animasi 2D milik proyek. Ikon tiket mengikuti fungsi portal. |
| R-24 | PASS | Navigasi membuka komposer, tiga tampilan tiket dan dua aplikasi. Semua tautan tersebut diuji. |
| R-25 | PASS | Pemeriksaan kontras otomatis lulus pada ke-20 tampilan. |
| R-26 | PASS | Uji menjalankan pengiriman, penyaringan, unduhan, pembuatan berkas, penyegaran dan undangan. |
| R-27 | PASS | Uji memeriksa daftar kosong, pencarian tanpa hasil, pemuatan, validasi dan pemulihan koneksi. |
| R-28 | PASS | Kolom memberi panduan sesuai jawaban pemeriksaan awal. Portal tidak memiliki bagian FAQ. |
| R-32 | PASS | Tautan lewati navigasi, Tab, Enter, Ctrl+Enter dan Escape memindahkan fokus atau menjalankan tindakan yang sesuai. |
| R-33 | PASS | React, gaya dan gambar penanda tab tersedia di `src/`. Peramban memakai hasil build. |
| R-34 | PASS | Tema terang digunakan pada komposer, daftar, bukti dan dialog. |
| R-35 | PASS | Build, uji interaksi dan pemeriksaan tambahan di atas lulus. |
| R-36 | PASS | Aplikasi terhubung menjelaskan ruang uji internal. Hasil perbaikan mengikuti verifikasi server. |
| R-37 | PASS | Arahan awal menetapkan ruang kerja IT berbahasa Indonesia, palet terang, aksen kobalt dan Tara 2D. |
| R-38 | PASS | Isi tiket, izin, potongan sumber, tim tujuan dan status berasal dari API. |
| R-39 | PASS | Dokumen memiliki bahasa, judul, penanda wilayah dan label. Dialog mengembalikan fokus. Tara menghormati preferensi gerak. |
| R-40 | PASS | Kanvas memiliki ukuran tetap. Ikon, gambar karakter, modul dan fon berasal dari aplikasi lokal. |

### Tujuan visual

| Aturan | Hasil | Alasan |
| --- | --- | --- |
| R-01 | PASS | Latar polos menjaga kontras teks dan memusatkan perhatian pada laporan. |
| R-04 | PASS | Ikon Phosphor membedakan jenis bukti, aplikasi, status dan tindakan. |
| R-06 | PASS | Fira Sans memperjelas huruf pada label pendek. Fira Code menyelaraskan nomor baris dan cuplikan teknis. |
| R-07 | PASS | Garis vertikal hanya muncul untuk menghubungkan langkah pemeriksaan atau memisahkan kolom. |
| R-08 | PASS | Panah diagonal membuka aplikasi. Panah mendatar mengarah ke laporan, daftar atau halaman sebelumnya. |
| R-09 | PASS | Ikon dan teks bersama-sama menyatakan hasil setiap tiket. |
| R-10 | PASS | Dialog berlatar padat memisahkan tindakan berbagi dari isi ruang kerja. |
| R-12 | PASS | Bayangan menandai dialog yang berada di atas halaman aktif. |
| R-13 | PASS | Cincin biru menandai fokus masukan atau papan ketik. |
| R-14 | PASS | Daftar memakai baris ringkas. Detail mengutamakan jawaban, bukti dan pihak penanggung jawab. |
| R-19 | PASS | Tara melambai sekali, memeriksa saat proses aktif dan merayakan hasil terverifikasi. Langkah pemeriksaan bergeser lima piksel ketika muncul. |
| R-22 | PASS | Karakter gajah berasal dari `storefront/lib/tara-art.mjs` yang dipakai bersama. |

### Karakter

| Aspek | Hasil | Bukti |
| --- | --- | --- |
| Intensitas | PASS | ENERGY 1, RHYTHM 2, MOTION 2 sesuai arahan portal. |
| Konsistensi | PASS | Area menulis lapang, antrean lebih rapat dan riwayat mengikuti panjang bukti. |
| Fokus | PASS | Laporan, pemilihan tiket dan pemeriksaan masing-masing memiliki halaman utama. |
| Jarak | PASS | Ruang memisahkan komposer, daftar dan tanggung jawab tim. Kolom menjadi satu pada layar sempit. |
| Aksen | PASS | Kobalt menandai navigasi aktif dan tindakan utama. |
| Identitas | PASS | Ikon tiket miring dan gerak tangan Tara mengikat komposer dengan pemeriksaan. |
| Arahan | PASS | Desain berangkat dari kebutuhan pelaporan sederhana dan penelusuran bukti oleh IT. |

### Ketelitian

| Aturan | Hasil | Bukti |
| --- | --- | --- |
| C-1 | PASS | Setiap teknik visual di atas menjawab kebutuhan membaca, menavigasi atau mengirim laporan. |
| C-2 | PASS | Pengujian tambahan mencakup hapus filter, buka catatan, kembali, undangan dan coba lagi. |
| C-3 | PASS | Halaman pertama langsung menerima laporan. Riwayat muncul ketika server memiliki tiket. |
| C-4 | PASS | Uji mencakup teks panjang, dua tab, koneksi terputus, layar sempit dan keyboard. |
| C-5 | PASS | Pemeriksaan teknis menampilkan data dari proses yang benar-benar dijalankan. |
| R-05 | PASS | Komposer, antrean dan pemeriksaan memakai komposisi berbeda sesuai tugas. |
| R-11 | PASS | Sudut kontrol kecil, lingkaran pada urutan bukti dan baris daftar lurus menandai fungsi berbeda. |
| R-15 | PASS | “Kirim laporan”, “Buat laporan berikutnya” dan “Unduh CSV” menjelaskan hasil tindakan. |
| R-16 | PASS | Petunjuk meminta gejala dengan bahasa sehari-hari. |
| R-20 | PASS | Gerak Tara terkait dengan tindakan dan hasil pemeriksaan. |
| R-21 | PASS | Tema terang mendukung pembacaan teks. Latar gelap dipakai untuk cuplikan kode. |
| R-29 | PASS | Putih, arang, abu dan aksen kobalt membentuk dasar. Warna status punya label tertulis. |
| R-30 | PASS | Bentuk tiket dan ilustrasi Tara khusus untuk alur dukungan ini. |
| R-31 | PASS | Alasan pilihan tampilan tercatat pada tabel tujuan visual. |
