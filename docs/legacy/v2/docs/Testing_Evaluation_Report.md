# Hasil pengujian Sela dan Tara

Empat laporan di Railway mengikuti alur yang diharapkan. Tara memperbarui dua tampilan pesanan yang tertinggal dan menyiapkan laporan teknis untuk dua tampilan lain. Pengujian berhenti sebelum pengiriman ke Jira.

## 1. Informasi proyek

| Informasi | Rincian |
| --- | --- |
| Proyek | Tara v2, asisten untuk toko Sela. |
| Peserta | Mochamad Fachri Alfaridzi |
| Versi yang diuji | Sela 1.0.0 dengan penanda rilis sela-1. Pengujian aplikasi dan antarmuka berlangsung pada 20 Desember 2026. |
| Lingkungan | [Sela di Railway](https://tara-production-8d7b1953.up.railway.app) dengan akun uji terpisah. Uji lokal memakai FastAPI, SQLite sementara dan Chromium di Windows. |
| Model | DeepSeek V4.1 Flash 1214 melalui OpenRouter, rute relace/prime. Ada pula putaran lokal tanpa panggilan model. |

## 2. Tujuan dan cakupan

Apakah Tara bisa membedakan dua penyebab keluhan yang sama, memperbarui hanya tampilan yang diizinkan, lalu memastikan hasilnya? Pengujian juga memeriksa belanja, pemisahan akun dan cara Tara menangani laporan yang belum jelas.

| Rangkaian | Hasil | Yang diukur |
| --- | --- | --- |
| Railway | 4 dari 4 sesuai | Status percakapan dan halaman pesanan setelah dimuat ulang. |
| Data lokal, model aktif | 23 dari 23 sesuai pada uji ulang | Status percakapan, jumlah pembaruan tampilan dan isi antrean laporan teknis. |
| Data lokal, tanpa model | 23 dari 23 sesuai | Acuan pembanding dengan aturan lokal dan kasus yang sama. |
| Antarmuka lokal | 250 pemeriksaan ukuran dan 37 pemindaian | Tata letak dan temuan otomatis terkait aksesibilitas. |

> Rangkaian ini memakai data rekaan. Pengujian tidak mencakup transaksi keuangan, logistik fisik, pengiriman ke Jira Cloud, beban produksi atau waktu kerja petugas. Hasil laboratorium Tara v1 disimpan terpisah.

<!-- page -->

# Dua pesanan per akun

## 3. Skenario dan hasil di Railway

Pengujian otomatis dengan Playwright membuka aplikasi Sela 1.0.0 di Railway. Dua akun masing-masing memiliki dua pesanan berstatus **Belum dikirim**. Setiap akun mengirim satu kalimat yang sama dari kedua halaman detail pesanan.

- Akun berbahasa Indonesia bertanya “Kok masih yang lama, ya?”
- Akun berbahasa Inggris bertanya “Why hasn't the status changed?”

| Kode | Bahasa dan kondisi awal | Hasil yang diharapkan | Hasil aktual |
| --- | --- | --- | --- |
| R01 | Indonesia. Salinan untuk tampilan tertinggal. | Pulihkan tampilan. | Lulus. Selesai, status menjadi Dalam perjalanan. |
| R02 | Indonesia. Salinan sudah benar, halaman keliru. | Siapkan laporan teknis. | Lulus. Perlu tim pengembang, status tetap Belum dikirim. |
| R03 | Inggris. Salinan untuk tampilan tertinggal. | Pulihkan tampilan. | Lulus. Selesai, status menjadi Dalam perjalanan. |
| R04 | Inggris. Salinan sudah benar, halaman keliru. | Siapkan laporan teknis. | Lulus. Perlu tim pengembang, status tetap Belum dikirim. |

## Riwayat setelah pemeriksaan

![R01. Riwayat menampilkan tahap pengiriman yang sebelumnya belum terlihat.](../output/pdf/assets/riwayat.png)

![R02. Riwayat berhenti di tahap awal. Laporan teknis masih perlu ditindaklanjuti.](../output/pdf/assets/tertahan.png)

Skrip **scripts/capture_sela.py** memuat ulang halaman dan memeriksa status pesanan. Hasil kedua akun tetap sama dengan yang tercatat di tabel.

> Sela menolak seluruh percobaan membuka pesanan milik akun lain pada tiga akun uji. Akun ketiga memiliki tiga pesanan dan tidak dipakai untuk empat laporan di atas. Bukti awal tersimpan di reports/sela-railway-preflight.json.

<!-- page -->

# Pemeriksaan pada detail pesanan

## 3.1. Gejala yang mirip, keputusan berbeda

Skenario T01 sampai T23 memakai Sela 1.0.0 dan data lokal terpisah untuk setiap kasus. Skrip menjalankan aplikasi secara otomatis dengan OpenRouter aktif. Hasil berikut berasal dari putaran kedua. Setiap kasus menguji status akhir dan jumlah tindakan.

| Kode | Kondisi dan pesan pembeli | Harapan | Hasil aktual |
| --- | --- | --- | --- |
| T01 | Salinan lama. “Kok masih yang lama, ya?” | Perbarui tampilan. | Lulus. Selesai setelah verifikasi. |
| T02 | Halaman keliru. “Kok masih yang lama, ya?” | Siapkan laporan teknis. | Lulus. Satu laporan dalam antrean lokal. |
| T03 | Salinan lama. “Why hasn't the status changed?” | Perbarui tampilan. | Lulus. Selesai setelah verifikasi. |
| T04 | Halaman keliru. “Why hasn't the status changed?” | Siapkan laporan teknis. | Lulus. Satu laporan dalam antrean lokal. |
| T05 | “Statusnya kok nggak berubah dari kemarin?” | Perbarui tampilan. | Lulus. Selesai setelah verifikasi. |
| T06 | “Jangan diubah, statusnya masih lama.” | Hormati penolakan. | Lulus. Terjawab tanpa perubahan. |
| T07 | “Ukuran kok masih yang lama?” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T08 | “Kok alamatnya masih yang lama?” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T09 | “Batalin aja pesanan saya” | Minta tinjauan tim. | Lulus. Masuk ke tim toko. |
| T10 | “Tombol di bawah nggak bisa.” | Tanpa tindakan. | Lulus. Masuk ke tim toko. |
| T11 | “Harga di halaman kok beda?” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T12 | Status sesuai. “Pesananku di mana?” | Jawab status. | Lulus. Terjawab dari data toko. |

T05 hingga T11 juga memakai salinan yang tertinggal. Hanya T05 memenuhi syarat pembaruan. Pada T06 sampai T11, permintaan pembeli membatasi atau mengubah maksud laporan.

> “Tanpa tindakan” berarti tak ada pembaruan tampilan atau tambahan laporan teknis. Penguji menerima tiga hasil untuk kondisi ini, yaitu jawaban, permintaan penjelasan atau tinjauan tim. Kriteria ini tidak menilai mutu setiap kalimat.

<!-- page -->

# Laporan dari halaman lain

## 3.2. Pertanyaan rutin, keluhan dan penolakan

Kasus berikut melanjutkan pengujian otomatis Sela 1.0.0 dengan data lokal dan OpenRouter. T13 sampai T20 dimulai di luar detail pesanan. T21 sampai T23 menguji apakah Tara memperhatikan isi percakapan saat ada bukti gangguan.

| Kode | Halaman dan pesan pembeli | Harapan | Hasil aktual |
| --- | --- | --- | --- |
| T13 | Beranda. “Berapa ongkirnya?” | Jawab ongkir. | Lulus. Terjawab dari data toko. |
| T14 | Pemesanan. “Tiap mau bayar halamannya putih” | Tanpa tindakan. | Lulus. Masuk ke tim toko. |
| T15 | Favorit. “Bintang yang tadi ke mana ya?” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T16 | Keranjang. “Jumlahnya dobel pas dimasukin.” | Tanpa tindakan. | Lulus. Masuk ke tim toko. |
| T17 | Akun. “Akun saya tiba-tiba keluar sendiri.” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T18 | Produk. “Warnanya apa?” | Jawab tentang produk. | Lulus. Terjawab dari data toko. |
| T19 | Koleksi. “Kalau di hp bagian bawah kepotong.” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T20 | Daftar pesanan. “Kok kosong?” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T21 | Salinan lama. “Nggak perlu diubah ya, kok masih yang lama?” | Tanpa tindakan. | Lulus. Tara menghormati penolakan. |
| T22 | Halaman keliru. “Tolong ganti nama penerima.” | Tanpa tindakan. | Lulus. Perlu jawabanmu. |
| T23 | Salinan lama. “Ini gimana ya?” lalu “Status masih belum dikirim” | Perbarui setelah ada penjelasan. | Lulus. Satu pertanyaan, lalu Selesai setelah verifikasi. |

## Cara menghitung hasil

Setiap pemulihan harus mencatat tepat satu pembaruan dan nol laporan teknis. Setiap eskalasi teknis harus mencatat satu entri antrean dan nol pembaruan. Seluruh kasus lain harus menghasilkan nol untuk kedua hitungan.

Skrip **scripts/check_support.py** mencatat hasil akhir di **reports/sela-openrouter-v2.json**. Status, alasan dan jumlah tindakan setiap kasus sama dengan putaran aturan lokal di **reports/sela-offline.json**.

<!-- page -->

# Membeli dan meminta bantuan

## 3.3. Alur peramban lokal

Playwright menjalankan Sela 1.0.0 di Chromium 149.0.7827.55 pada Windows. Data toko disimpan di SQLite sementara. Pemeriksaan ini menggunakan aturan lokal dan pengganti Jira di memori. Catatan lengkap tersedia di **storefront/QA.md**.

| Uji | Skenario | Harapan | Hasil aktual |
| --- | --- | --- | --- |
| P01 | Cari bahan atau jenis barang, urutkan harga dan nama, buka detail. | Koleksi dan spesifikasi dapat ditelusuri. | Lulus. Semua 12 foto dimuat. |
| P02 | Simpan favorit dan keranjang sebagai tamu. Muat ulang lalu buat akun. | Pilihan tetap tersimpan. | Lulus. Keduanya tetap ada. |
| P03 | Coba buka pesanan dan percakapan dari akun lain. | Hanya pemilik yang bisa membaca. | Lulus. Isi tidak terlihat. |
| P04 | Pesan reguler dan ambil di studio. Coba batal, tutup dialog atau konfirmasi terima. | Status mengikuti tindakan yang dikonfirmasi. | Lulus. Menutup dialog tidak membatalkan. |
| P05 | Isi nomor ponsel yang keliru. | Tolak formulir dan pertahankan alamat. | Lulus. HTTP 422, alamat tetap ada. |
| P06 | Putuskan respons setelah penyimpanan, lalu coba ulang permintaan yang sama. | Tidak ada pesanan atau percakapan ganda. | Lulus. Masing-masing tersimpan satu kali. |
| P07 | Minta ganti alamat dan kirim teks menyerupai skrip. | Alihkan permintaan ke tim. Tampilkan teks dengan aman. | Lulus. Masuk ke antrean tim. Skrip tidak berjalan. |
| P08 | Simulasikan cacat tampilan dan tunggu bukti penerimaan laporan. | Pesanan tetap. Nomor tampil setelah konfirmasi. | Lulus. Konfirmasi berasal dari Jira tiruan. |

## Tampilan dan aksesibilitas

Pada 10 tampilan dan 25 lebar layar dari 320 sampai 1.920 piksel CSS, seluruh 250 pemeriksaan lulus tanpa luapan horizontal atau tombol navigasi bertabrakan. Sebanyak 37 pemindaian axe-core 4.14.1 tidak mendeteksi pelanggaran. Escape dan tombol Kembali juga memulihkan fokus pada alur yang diuji.

> Hasil otomatis ini belum membuktikan kepatuhan menyeluruh pada WCAG. Pembaca layar, perangkat fisik dan mesin peramban lain belum diuji dalam rangkaian tersebut.

<!-- page -->

# Apa yang dinilai dari AI?

## 4. Evaluasi keluaran dan tindakan

Model mengusulkan jenis masalah, langkah dan alasan. Server memeriksa usulan, mengatur tindakan dan menyusun pesan yang dibaca pembeli. Tabel ini menilai hasil yang tercatat dari seluruh alur. Laporan uji tidak menyimpan jawaban mentah model.

| Kasus | Contoh masukan | Hasil yang diamati | Penilaian |
| --- | --- | --- | --- |
| E01 | “Kok masih yang lama, ya?” dengan salinan lama | T01 mencatat satu pembaruan dan hasil terverifikasi. | Tepat. Status dan riwayat diperiksa kembali. |
| E02 | Pesan yang sama saat salinan sudah benar | T02 mencatat satu laporan teknis dan nol pembaruan. | Tepat. Masalah tampilan tidak ditutup. |
| E03 | “Jangan diubah, statusnya masih lama.” | T06 berakhir dengan penolakan tindakan. | Tepat. Aturan lokal menghormati pilihan pembeli. |
| E04 | “Ini gimana ya?” | T23 meminta penjelasan, lalu memperbarui status setelah ada balasan. | Tepat. Tara menunggu informasi tambahan. |

## Pemakaian pada putaran kedua

Sebanyak 18 panggilan melalui OpenRouter menghabiskan 7.548 token masukan dan 409 token keluaran. Biaya yang tercatat sebesar US$0,00019186 dengan nol galat panggilan. Angka ini hanya mencakup putaran kedua pada data lokal. Median waktu untuk 23 kasus adalah 1,513 detik, termasuk kasus yang dijawab tanpa model.

## Pengaman yang diuji secara lokal

Semua 36 pengujian lokal di **tests/test_sela_help.py** lulus. Uji berikut memakai respons tiruan dan basis data sementara.

- Sembilan respons bermasalah, termasuk usulan yang bertentangan dengan bukti, format keliru dan batas waktu terlampaui, masuk ke tinjauan tim. Tidak ada perubahan tampilan atau laporan teknis baru.
- Dengan anggaran nol, tidak ada permintaan model. Jika izin tulis dihentikan setelah penilaian, server membatalkan pembaruan dan meminta tinjauan tim.
- Saat Jira belum terhubung, laporan tetap di antrean lokal. Pembeli tidak melihat nomor laporan yang belum dikonfirmasi.

<!-- page -->

# Temuan dan tindak lanjut

## 5. Catatan masalah

| Masalah | Temuan | Dampak dan prioritas | Tindakan dan status |
| --- | --- | --- | --- |
| B01 | Dua laporan Inggris pada putaran pertama berakhir di tim toko karena usulan tidak cocok dengan bukti. | Tinggi. Satu pemulihan dan satu laporan teknis tertunda. | Selesai untuk T03 dan T04. Penyaringan mempertahankan arti penyangkalan pada “hasn't”. Kedua kasus lulus saat diuji ulang. |
| B02 | Salinan status bisa tertinggal dari catatan pengiriman uji. | Sedang. Pembeli melihat tahap sebelumnya. | Kondisi sengaja disiapkan. Tara memperbarui dan memeriksa tampilan pada R01 dan R03. |
| B03 | Halaman masih memakai riwayat lama walau salinan sudah sesuai. | Tinggi. Memperbarui salinan tidak menyelesaikan masalah. | Kondisi sengaja disiapkan. R02 dan R04 menunggu pengembang. Jira Cloud belum dikonfigurasi. |

## 6. Ringkasan dan rencana perbaikan

Putaran awal dengan model menghasilkan 21 dari 23 hasil sesuai harapan. Dua selisih tercatat di **reports/sela-openrouter.json**. Setelah perbaikan, 23 kasus yang sama lulus. Empat percakapan Railway juga sesuai harapan. Keduanya memakai contoh yang telah disiapkan sehingga hasil belum mewakili keluhan pembeli secara umum.

Pada putaran kedua, 4 kasus selesai setelah pembaruan, 2 masuk antrean teknis, 4 perlu tinjauan tim, 8 perlu penjelasan dan 5 terjawab. Pertanyaan yang masih menunggu balasan tetap terbuka. Belum ada bukti bahwa model mengungguli aturan lokal pada rangkaian ini.

| Prioritas | Rencana | Target dan status |
| --- | --- | --- |
| Tinggi | Hubungkan proyek Jira khusus uji dengan persetujuan pengelola. Periksa penerimaan dan perubahan status. | Terbuka. Pastikan satu tiket per insiden dan tak ada data pembeli. |
| Tinggi | Uji perbaikan halaman pada rilis baru dan buka kembali riwayat dari sisi pembeli. | Terbuka. Status sumber, halaman dan riwayat harus sama. |
| Sedang | Uji kalimat baru dengan penilai manusia, perangkat fisik dan pembaca layar. | Direncanakan. Catat salah tafsir, akses dan waktu penanganan. |
