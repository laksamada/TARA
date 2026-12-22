# Pemeriksaan antarmuka Sela

Playwright menjalankan Chromium 149.0.7827.55 di Windows. FastAPI menyajikan hasil build Next.js dan API dari satu alamat. Tes lokal memakai basis data sementara, akun contoh dan aturan lokal. Tes OpenRouter dan pemeriksaan Railway dilaporkan terpisah.

## Ulangi pengujian

Gunakan lingkungan Python dari [petunjuk instalasi](../README.md) di direktori proyek. Jalankan satu tes peramban per port.

```powershell
npm.cmd --prefix storefront ci --no-fund --no-audit
npm.cmd --prefix storefront run build
npm.cmd --prefix storefront run typecheck
python -m playwright install chromium
$env:PYTHONPATH = "$PWD"
foreach ($case in @("flow","handoff","control","resilience","quality","screens","motion_check","reduced")) {
    python -B "scripts/storefront/$case.py"
    if ($LASTEXITCODE) { throw $case }
}
python -m scripts.check_support --no-save
```

## Laporan teknis

Dari 25 skenario, sembilan pertanyaan belanja diarahkan ke **Panduan belanja** tanpa percakapan teknis. Tiga belas laporan gangguan memerlukan pemeriksaan IT. Tiga kasus mencapai batas stok atau jumlah yang dapat dibuktikan dari keranjang. Pada setiap skenario, penguji memastikan stok, isi keranjang, status dan riwayat pesanan tetap utuh. Antrean Jira kosong.

Pada [uji awal dengan OpenRouter](../reports/sela-technical-openrouter-v3.json), 19 dari 25 kasus sesuai acuan. Meminta model mengulang fakta yang sudah diketahui server menghasilkan enam ketidaksesuaian. Server sekarang memegang bukti. Model hanya memilih untuk meminta satu rincian atau mengarahkan ke IT. [Uji ulang lokal](../reports/sela-technical-offline-r4.json) dan [uji ulang OpenRouter](../reports/sela-technical-openrouter-r4.json) lulus 25 dari 25. Model menerima 13 permintaan pada putaran terakhir, tanpa galat panggilan.

Tampilan pesanan membaca peristiwa yang tersimpan di revisi yang sama. Pekerja laporan teknis tidak memiliki operasi untuk mengganti status. [Pemeriksaan Railway](../reports/sela-railway-r5.json) memeriksa tujuh pesanan pada tiga akun dan penolakan akses ke pesanan milik akun lain. Status percakapan lama yang masih tersimpan berasal dari versi terdahulu.

## Pengujian peramban

| Alur | Hasil | Bukti |
| --- | --- | --- |
| Katalog | Lulus | Kategori, pencarian, detail dan daftar favorit bisa dibuka. Semua 12 foto produk dapat dibaca dan memiliki rasio persegi. Seluruh permintaan aset berasal dari situs yang sama. |
| Akun | Lulus | Favorit dan keranjang pengunjung tetap ada setelah halaman dimuat ulang dan akun dibuat. Akun lain tidak dapat membaca pesanan atau riwayat laporan pemilik. |
| Pemesanan | Lulus | Perubahan jumlah, hapus barang, pengiriman reguler, ambil di studio, pembatalan dan konfirmasi penerimaan berjalan pada pesanan latihan. |
| Respons hilang | Lulus | Penguji memutus respons setelah satu pesanan dan satu laporan tersimpan. Browser mencoba lagi dengan ID yang sama dan tidak membuat duplikat. Nomor telepon yang tidak sah juga ditolak tanpa menghapus isian lain. |
| Gangguan situs | Lulus | Laporan tombol tertutup di HP mencapai antrean privat. Pesan dari petugas tampil di riwayat. Pesanan tetap dalam perjalanan. Permintaan mengganti alamat diarahkan ke panduan. |
| Data masukan | Lulus | Masukan menyerupai kode ditampilkan sebagai teks. Percakapan panjang dapat dibuka pada lebar 320 piksel. Tidak ada entri Jira. |
| Ukuran layar | Lulus | Sepuluh tampilan pada 25 lebar dari 320 sampai 1.920 piksel CSS menghasilkan 250 pemeriksaan tanpa luapan mendatar atau tabrakan tombol navigasi. |
| Aksesibilitas | Lulus | Semua 37 pemindaian axe-core lulus. Ada 27 pemindaian alur belanja, enam alur petugas dan empat kontrol tambahan. Dialog, menu, tombol Escape, pengembalian fokus dan preferensi gerak juga diuji. |
| Karakter | Lulus | Sebelas cuplikan lambaian dan empat cuplikan pemeriksaan berbeda. Ketika pengurangan gerak aktif, 12 cuplikan pembukaan menghasilkan satu gambar yang sama. Laporan yang belum selesai tidak memicu gerakan berhasil. |

[Pengujian otomatis](../reports/tara-tests.json) meliputi 27 tes transaksi, 44 tes penerimaan laporan Sela dan 59 tes konektor Jira. Jira memakai respons pengganti lokal. Hasil Chromium belum mencakup perangkat fisik, pembaca layar, mesin peramban lain atau tingkat aksesibilitas secara menyeluruh.

## Pemeriksaan desain

### Persyaratan utama

| Aturan | Hasil | Bukti |
| --- | --- | --- |
| R-02 | PASS | Pemeriksaan teks di `app`, `components` dan `lib` menemukan nol tanda pisah panjang. |
| R-03 | PASS | Uji lebar layar mencakup 320 piksel dan kedua sisi batas tata letak utama. |
| R-17 | PASS | Harga, jumlah, total dan ketersediaan berasal dari katalog dan pesanan. |
| R-18 | PASS | Halaman produk menampilkan bahan dan ukuran tanpa testimoni. |
| R-23 | PASS | Identitas Sela, foto perlengkapan rumah dan gerakan gajah mengikuti arahan desain khusus toko ini. |
| R-24 | PASS | Tautan navigasi membuka koleksi, kategori, favorit, keranjang, akun dan pesanan. |
| R-25 | PASS | Pemindaian kontras lulus setelah animasi panel dan notifikasi memakai pergeseran tanpa memudarkan teks. |
| R-26 | PASS | Pengujian mengubah pilihan produk, data akun, pesanan, dan riwayat percakapan melalui API. |
| R-27 | PASS | Situs memiliki pesan pemuatan, pencarian kosong, favorit kosong, keranjang kosong, data tidak sah dan sambungan terputus. |
| R-28 | PASS | Pembeli dapat melaporkan gangguan situs dari halaman yang bermasalah. |
| R-32 | PASS | Tautan lewati navigasi, menu, masukan pencarian, dialog, tombol Enter dan Escape diuji lewat papan ketik. |
| R-33 | PASS | Komponen dan gaya disimpan di berkas sumber. Pengujian dijalankan terhadap hasil build. |
| R-34 | PASS | Satu tema terang berlaku di seluruh alur, termasuk panel bantuan. |
| R-35 | PASS | Build lokal dan pengujian interaksi pada tabel di atas berhasil. |
| R-36 | PASS | Pengguna melihat batas pengujian sebelum memesan. Antarmuka tidak menjanjikan pembayaran atau pengiriman fisik. |
| R-37 | PASS | Arahan desain menentukan fotografi hangat, latar terang, tipografi besar dan aksen terbatas sebelum implementasi. |
| R-38 | PASS | Deskripsi dan spesifikasi produk berasal dari katalog Sela. Riwayat dan status mengikuti respons layanan. |
| R-39 | PASS | Dokumen berbahasa Indonesia, dialog asli peramban, label kolom, teks alternatif dan fokus terlihat digunakan pada alur utama. |
| R-40 | PASS | Peramban melaporkan pemuatan gambar utama `eager` dan prioritas `high`. Area foto dan maskot memiliki ukuran tetap atau rasio terukur. Semua sumber daya berasal dari alamat yang sama. |

### Tujuan visual

| Aturan | Hasil | Alasan |
| --- | --- | --- |
| R-01 | PASS | Sorot dan bayangan pada lampu berasal dari foto agar bahannya terlihat jelas. |
| R-04 | PASS | Ikon Phosphor membedakan pencarian, favorit, akun, keranjang dan jenis pengiriman. |
| R-06 | PASS | Plus Jakarta Sans memberi bentuk jelas pada harga dan nama. Instrument Serif miring membedakan judul editorial dari data transaksi. |
| R-07 | PASS | Ruang kosong pada dinding dalam foto menjadi tempat judul utama. |
| R-08 | PASS | Panah diagonal membawa pembeli ke produk dalam foto. Panah mendatar mengarah ke langkah berikutnya. |
| R-09 | PASS | Angka di keranjang menunjukkan jumlah barang yang tersimpan. |
| R-10 | PASS | Panel bantuan berlatar padat agar teks terbaca di atas foto dan daftar pesanan. |
| R-12 | PASS | Pemisah tipis dan jarak mengelompokkan rincian pesanan tanpa bayangan kartu. |
| R-13 | PASS | Warna tombol dan cincin fokus menunjukkan tindakan serta lokasi papan ketik. |
| R-14 | PASS | Foto katalog berukuran seragam memudahkan perbandingan. Foto editorial yang lebih lebar menunjukkan produk di ruang nyata. |
| R-19 | PASS | Pergeseran panel menandai perpindahan fokus. Gerak Tara mengikuti pembukaan panel dan pemeriksaan laporan. |
| R-22 | PASS | Gajah Tara menggunakan rancangan maskot yang diberikan untuk pelaporan gangguan situs. |

### Karakter

| Pemeriksaan | Hasil | Bukti |
| --- | --- | --- |
| Intensitas | PASS | ENERGY 2, RHYTHM 3, MOTION 2. |
| Konsistensi | PASS | Foto memenuhi lebar awal, empat pilihan memberi jeda, lalu potret tekstil memperlihatkan detail bahan. |
| Fokus | PASS | Setiap tahap mengutamakan produk, langkah pemesanan, atau status yang sedang diperiksa. |
| Ruang | PASS | Pemisahan kolom memperjelas hubungan formulir dengan ringkasan harga dan menyatu vertikal pada ponsel. |
| Aksen | PASS | Warna merah kesemek lampu Aruna terulang pada tindakan utama. |
| Identitas | PASS | Bentuk huruf khusus Sela, judul miring dan ilustrasi Tara berulang di lokasi yang relevan. |
| Arahan | PASS | Pilihan tipografi, skala gambar dan palet mengikuti toko perlengkapan rumah dengan cahaya hangat. |

### Konsistensi dan ketelitian

| Aturan | Hasil | Bukti |
| --- | --- | --- |
| C-1 | PASS | Palet, ukuran dan urutan informasi mengikuti fungsi belanja dan bantuan. |
| C-2 | PASS | Uji tambahan meliputi tombol lihat sandi, ubah alamat, ubah pencarian, kembali, lanjut belanja dan riwayat. |
| C-3 | PASS | Alur utama menampilkan barang yang dapat dipilih dan tindakan yang tersedia untuk pesanan. |
| C-4 | PASS | Pengujian mencakup data kosong, pesan panjang, lebar sempit, papan ketik, kesalahan dan percobaan ulang. |
| C-5 | PASS | Ringkasan harga dan pembaruan memakai data server. |
| R-05 | PASS | Komposisi Aruna dan tekstil Laras mengapit empat pilihan kategori. |
| R-11 | PASS | Foto bersudut lurus, tombol memiliki sudut kecil dan bentuk pesan menunjukkan pengirim. |
| R-15 | PASS | “Lihat lampu Aruna”, “Masuk keranjang” dan “Buat pesanan” menjelaskan hasil tindakan. |
| R-16 | PASS | Keterangan barang menjelaskan bahan, penggunaan dan ukuran. |
| R-20 | PASS | Warna lampu Aruna, foto Laras, tulisan Sela dan gerak Tara menghubungkan pengalaman toko. |
| R-21 | PASS | Latar terang menjaga konsistensi dengan warna hangat pada fotografi produk. |
| R-29 | PASS | Warna dasar gading, arang dan abu hangat dipadukan dengan satu aksen merah. |
| R-30 | PASS | Toko menggunakan identitas dan katalog khusus Sela. |
| R-31 | PASS | Setiap kelompok keputusan visual memiliki alasan di tabel tujuan visual. |
