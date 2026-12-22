# Melaporkan gangguan aplikasi

## 1. Kapan memakai Tara?

Gunakan Tara saat aplikasi kerja gagal menjalankan fungsi yang kamu perlukan. Ceritakan gejalanya. Tara akan menelusuri penyebabnya jika ada akses, menguji perbaikan yang sudah disetujui atau meneruskan bukti kepada tim yang tepat.

![Pilih Laporan baru untuk melaporkan gangguan. Dua aplikasi latihan tersedia di menu kiri.](../output/pdf/assets/portal.png)

## 2. Akses ke ruang latihan IT

1. Buka [portal Tara](https://tara-production-8d7b1953.up.railway.app/tara/). Gunakan peramban di komputer atau ponsel dengan koneksi internet, JavaScript dan kuki situs aktif.
2. Ruang latihan dibuat otomatis tanpa pendaftaran. Kembali dengan peramban yang sama untuk melihat tiketmu. Sesi berlaku hingga 14 hari.

> Semua contoh memakai aplikasi dan data latihan. Hindari nama orang, tautan internal, nomor pribadi, kata sandi dan kode akses dalam laporan.

<!-- page -->

# Menulis laporan yang bisa diperiksa

## 3. Membuat tiket pertama

1. Buka **Laporan baru**. Di ponsel, tekan **Buka menu** untuk melihat navigasi.
2. Sebutkan tindakan yang kamu coba dan hasil yang muncul. Misalnya, “Setelah klik Kirim, halaman konfirmasi gagal dimuat.” Gunakan 3 sampai 800 karakter.
3. Tekan **Pilih aplikasi**. Jika aplikasi tidak terdaftar, pilih **Aplikasi lain** dan sebutkan nama aplikasinya dalam laporan.
4. Pilih **Kirim laporan** atau tekan Ctrl + Enter. Kamu juga bisa memakai Command + Enter di Mac. Jika diterima, laporan mendapat nomor tiket berawalan **TA-**.

Jika aplikasi latihan masih bisa dibuka, pilih **Laporkan masalah** di bawah formulir atau laporan mingguan. Tara akan memilih aplikasi yang sesuai. Jika formulir gagal, tautan ini membantu Tara memeriksa pengiriman yang benar.

## Saat Tara meminta penjelasan

![Tara meminta gejala yang lebih jelas karena selisih angka saja belum menunjukkan gangguan aplikasi.](../output/pdf/assets/perjelas.png)

Perbaiki tulisan di kotak yang sama, lalu kirim kembali. Misalnya, jika filter gagal, tulis “Setelah memilih tanggal, filter error dan angka di halaman tidak berubah.”

> Selama petunjuk ini muncul, tiket belum dibuat. Untuk analisis bisnis, hubungi pemilik data. Permintaan akun, izin atau fitur baru ditujukan kepada pengelola aplikasi.

<!-- page -->

# Saat konfirmasi tidak muncul

## 4.1. Periksa apakah pengajuan tersimpan

Di menu **Aplikasi terhubung**, buka **Formulir internal**. Tombol **Kirim** mengajukan permintaan dokumen di ruang latihan. Dua pesan berikut memerlukan langkah yang berbeda.

![Dokumen belum dipilih. Lengkapi pilihan sebelum mengirim. Pengajuan belum tersimpan.](../output/pdf/assets/wajib.png)

![Halaman konfirmasi gagal dimuat. Jangan kirim ulang. Pilih Laporkan masalah.](../output/pdf/assets/gagal.png)

## Jika halaman konfirmasi gagal

1. Tekan **Laporkan masalah** di bawah pesan kesalahan. Tulis “Habis klik Kirim, kok muncul error?” lalu pilih **Kirim laporan**.
2. Baca ringkasan pada tiket. Buka **Jejak pemeriksaan** untuk melihat apakah Tara menemukan pengajuan yang sama.

![Pada contoh ini, pengajuan sudah tersimpan. Tim Aplikasi perlu memperbaiki halaman konfirmasi.](../output/pdf/assets/alih.png)

> **Jangan kirim ulang jika pengajuan sudah tersimpan.** Jika hasil belum pasti, tunggu pemeriksaan tim. Setelah tim memperbaiki konfirmasi, tekan **Buka aplikasi** untuk melihat nomor pengajuan.

<!-- page -->

# Menguji unduhan berikutnya

## 4.2. Laporkan ekspor yang gagal

1. Buka **Laporan mingguan** dari menu aplikasi. Periksa periode dan keterangan di atas tombol **Unduh CSV**.
2. Jika ekspor gagal, tekan **Laporkan masalah**. Tulis “Laporan kok ga bisa diunduh ya?” lalu pilih **Kirim laporan**.
3. Baca hasilnya. Jika statusnya **Terverifikasi**, pilih **Buka aplikasi** lalu **Unduh CSV**. Buka berkas dengan aplikasi pengolah tabel.

![Periode pertama. Ekspor gagal dan tombol unduh belum aktif.](../output/pdf/assets/ekspor.png)

![Periode berikutnya. Perbaikan juga berlaku untuk data baru di ruang kerja yang sama.](../output/pdf/assets/periode.png)

## Cara memastikan unduhan sudah pulih

Cari tiga kolom bernama **Kampanye**, **Kunjungan** dan **Pendaftaran**. Nama seperti “Jakarta, Bandung 01” harus tetap utuh dalam satu sel. Periksa pula nama yang memiliki tanda petik.

Untuk mencoba data baru, pilih **Buat laporan berikutnya**. Pastikan nomor periode bertambah, unduh lagi dan periksa ketiga kolomnya. Langkah ini memajukan periode untuk semua anggota ruang latihan.

> Jika rekan sudah memulihkan unduhan, berkas mungkin langsung tersedia. Bila berkas tetap gagal dibuka, laporkan gejala yang kamu lihat dari halaman itu.

<!-- page -->

# Periksa hasil dengan data sendiri

## Coba satu nama kampanye

Buka **Laporan mingguan** dan lihat **Data sumber** untuk memeriksa isi periode aktif. Rekan satu ruang dapat melihat data laporan yang sama. Pakai nama dan angka rekaan saja.

1. Buka **Buat laporan dengan data sendiri**.
2. Isi nama kampanye. Coba sertakan tanda petik, koma, atau baris baru di tengah nama.
3. Masukkan jumlah kunjungan dan pendaftaran. Periksa kembali bila pendaftaran melebihi kunjungan.
4. Tekan **Buat laporan periode** sesuai nomor berikutnya. Satu kampanye ini menjadi laporan terbaru bagi semua anggota ruang.

![Nama memakai tanda petik dan koma. Sesi B diketik di baris kedua dalam kolom yang sama.](../output/pdf/assets/kampanye.png)

## Cocokkan berkas dengan layar

Pilih **Unduh CSV**. Buka berkas sebagai CSV UTF-8 dengan pemisah koma. Cocokkan setiap nilai dengan **Data sumber**. Pada contoh ini, nama lengkap tetap dalam satu sel, diikuti angka 373 dan 51.

![Data sumber periode baru. Nama dua baris tetap satu kampanye.](../output/pdf/assets/sumber.png)

> Bila periode berganti sebelum unduhan dimulai, periksa nomor terbaru lalu unduh lagi. Bila gejala tetap muncul setelah perbaikan, gunakan **Laporkan masalah** dan jelaskan apa yang terjadi.

<!-- page -->

# Tiket pribadi di ruang bersama

## 4.3. Temukan kembali hasil pemeriksaan

Buka **Kotak masuk**. Cari pesan, nomor tiket atau tim. Gunakan **Filter aplikasi** untuk mempersempit hasil.

![Dua baris terbawah memuat pesan yang sama. Buka tiap tiket untuk melihat perbedaan hasilnya.](../output/pdf/assets/kotak.png)

Pilih **Perlu tindak lanjut** untuk tiket yang menunggu tim IT atau pengembang. **Selesai** mencakup tiket dengan penjelasan, perbaikan terverifikasi atau penutupan oleh tim.

## 4.4. Undang rekan ke ruang kerja

1. Buka **Undang rekan**, lalu tekan **Salin tautan**. Kirim secara pribadi kepada satu rekan.
2. Minta rekan membuka tautan dan memilih **Gabung ke ruang kerja**. Jika sudah punya tiket, buka tautan di jendela privat.

![Setiap tautan hanya berlaku 15 menit dan dapat digunakan satu kali.](../output/pdf/assets/undangan.png)

Setiap orang hanya melihat tiketnya sendiri. Tiket dengan penyebab yang sama bisa berbagi nomor masalah **PB-**. Perbaikan berlaku untuk seluruh ruang kerja.

<!-- page -->

# Membaca hasil dan mengatasi kendala

## 5. Contoh laporan dan langkah berikutnya

Saat tiket masih **Menunggu**, **Sedang diperiksa** atau **Sedang diverifikasi**, biarkan proses berjalan. Kamu bisa menutup halaman dan kembali lewat Kotak masuk.

| Contoh | Hasil yang bisa muncul | Langkah berikutnya |
| --- | --- | --- |
| “Kenapa nggak bisa kirim?” saat dokumen belum dipilih | **Dijelaskan**. Formulir meminta dokumen wajib. | Pilih dokumen, lalu tekan Kirim. |
| “Kok gagal pas ngirim ya” setelah konfirmasi gagal | **Perlu pengembang**. Tara menemukan pengajuan yang tersimpan. | Jangan ulangi. Pantau tiket sampai ada perbaikan. |
| “Ekspor gagal lagi” saat nama berkoma memecah kolom CSV | **Terverifikasi**. Tara telah menguji versi yang diperbaiki. | Unduh berkas dan periksa isinya pada periode baru. |
| “Webnya nggak bisa dibuka” pada aplikasi yang belum terhubung | **Perlu tim IT**. Pemeriksaan perlu dilanjutkan oleh petugas. | Periksa tiket melalui menu Perlu tindak lanjut. |

## 6. Masalah umum dan batasan

| Kendala | Kemungkinan penyebab | Yang bisa kamu lakukan |
| --- | --- | --- |
| Tiket belum muncul | Tara meminta penjelasan atau koneksi terputus. | Baca petunjuk di kotak laporan. Periksa Kotak masuk sebelum mencoba lagi. |
| Riwayat kosong | Ada filter aktif, sesi berakhir atau peramban berbeda. | Hapus filter dan buka peramban semula. Menghapus kuki dapat memutus akses. |
| Undangan ditolak | Tautan sudah dipakai, kedaluwarsa atau ruang penuh. | Minta tautan baru. Ruang latihan memuat hingga 12 orang. |
| Hasil belum berubah | Tim masih memeriksa atau bukti belum cukup. | Tekan **Periksa pembaruan** di tiket yang menunggu tim. Jika sudah **Ditutup tim**, coba lagi fungsi yang diperbaiki. |

> Nomor masalah atau nomor Jira membantu pelacakan. Untuk memastikan gangguan sudah pulih, baca hasil verifikasi dan coba kembali fungsi yang gagal.
