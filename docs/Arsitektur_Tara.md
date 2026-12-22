# Arsitektur penanganan insiden

Tara v3 membantu tim IT menelusuri gangguan aplikasi. Pelapor menjelaskan gejala dari [portal Tara](https://tara-production-8d7b1953.up.railway.app/tara/), bahkan saat aplikasi yang ia pakai tidak bisa dibuka. Tara membedakan perilaku yang sesuai aturan dari kegagalan yang bisa diulangi, lalu menguji apakah perbaikan juga berlaku untuk pekerjaan berikutnya.

## 1. Alur pelapor

<!-- diagram -->

- **Pilih aplikasi** Mulai di portal atau buka Laporkan masalah dari aplikasi terhubung.
- **Jelaskan gejala** Sebutkan tindakan, hasil yang muncul dan fungsi yang gagal.
- **Periksa cakupan** Server menilai gejala sebelum memeriksa aplikasi.
- **Di luar cakupan** Arahkan pertanyaan bisnis atau permintaan akses ke pengelola layanan.
- **Perlu penjelasan** Minta pelapor memperjelas gejala di formulir yang sama.
- **Tiket dibuat** Pelapor mendapat nomor TA dan bisa mengikuti pemeriksaan.

## Tiga hasil pemeriksaan di aplikasi latihan

| Kondisi | Bukti yang dicari | Hasil yang dilihat pelapor |
| --- | --- | --- |
| UC-01. Formulir menolak isian kosong | Aturan mewajibkan pilihan dokumen. Percobaan itu belum menyimpan pengajuan. | **Dijelaskan**. Tara memberi petunjuk untuk melengkapi isian. |
| UC-02. Ekspor CSV gagal | Penulis lama memecah kolom. Versi yang sudah ditinjau mempertahankan isi setiap kolom. | **Terverifikasi** setelah berkas dapat dibuka dan data baru juga lulus uji. |
| UC-03. Konfirmasi gagal | Pengajuan tersimpan. Kode konfirmasi membaca nama kolom yang keliru. | **Perlu pengembang**. Pelapor diberi tahu agar tidak mengirim ulang. |

> Aplikasi lain yang belum terhubung tetap bisa dilaporkan. Jika pemeriksaan tidak tersedia, bukti belum cukup atau rekomendasi tidak sesuai, tiket masuk ke tim IT dan tetap terbuka.

<!-- page -->

# Cara Tara mengambil keputusan

## 2. Aliran data dan batas akses

Portal dan API menggunakan alamat yang sama. Setelah laporan diterima, pekerja latar dapat memeriksa tiket meskipun pelapor sudah menutup halaman. Jalur berikut berlaku untuk gejala yang cocok dengan salah satu pemeriksaan aplikasi.

<!-- chain -->

- **Portal** Kirim gejala, aplikasi, ID permintaan dan referensi bila ada.
- **API tiket** Periksa sesi, asal permintaan, token CSRF, isi dan sasaran.
- **Antrean** Simpan tiket. Pekerja mengambil hak pemeriksaan sementara.
- **Diagnosis** Periksa relevansi. Baca bukti dan ulangi kegagalan dengan data uji.
- **Keputusan** Cocokkan usulan dengan izin, versi aplikasi dan bukti terkini.
- **Hasil** Jelaskan aturan, serahkan bukti atau verifikasi perbaikan.

## Dua keputusan yang dapat dibantu model

1. **Pilih pemeriksaan.** Server mencocokkan gejala dengan aplikasi. Bila OpenRouter aktif, model menerima cuplikan gejala yang disaring, alur kerja dan nama pemeriksaan baca saja. Pilihannya terbatas pada memeriksa atau meminta tinjauan.
2. **Nilai bukti.** Untuk dugaan cacat yang berhasil diulangi, model menerima ringkasan bukti dan operasi yang diizinkan bila ada. Model dapat mengusulkan tinjauan, penyerahan ke pengembang atau aktivasi versi yang telah ditinjau.

Pydantic menolak bidang tambahan dan nilai di luar daftar. Server memeriksa kembali izin sebelum bertindak. Jika layanan model gagal, pekerjaan beralih ke IT. Mode aturan lokal dipilih terpisah untuk pengujian.

> Gejala yang dikirim ke model dibatasi hingga 320 karakter dari kosakata yang diizinkan. Log mentah, nomor pengajuan, baris data dan potongan kode tidak menjadi bagian permintaan. Penyaringan dapat kehilangan konteks. Pelapor tetap perlu menghindari data sensitif.

<!-- page -->

# Ekspor CSV untuk periode berikutnya

## 2.1. Laporan mingguan

Setiap ekspor memerlukan tiga kolom. Versi **csv-2.1** menyambung nilai dengan koma tanpa melindungi tanda baca di dalam nama. Aplikasi membaca ulang berkas dan menahan unduhan jika hasilnya berbeda dari data sumber.

1. Tara mengisolasi baris yang gagal dan menguji ulang tanpa pemicunya. Koma, petik awal atau baris baru dapat mengubah hasil pembacaan.
2. Server mencocokkan kode yang ditinjau dan menguji **csv-2.2** pada data sumber serta enam variasi teks.

![Uji pembanding mempertahankan satu nama yang memuat koma dalam satu kolom.](../output/pdf/assets/uji.png)

## Syarat aktivasi dan penutupan

| Langkah | Pemeriksaan | Jika syarat tidak terpenuhi |
| --- | --- | --- |
| Sebelum aktivasi | Cocokkan rilis, bagian kode yang disetujui, gejala, lima izin konektor dan izin tulis server. | Hentikan tindakan. Teruskan ke IT atau serahkan cacat yang terbukti kepada Tim Data. |
| Saat aktivasi | Simpan satu kunci operasi untuk masalah bersama. Uji ulang versi lama dan kandidat dalam transaksi. | Batalkan perubahan jika versi bergeser atau hasil uji berbeda. |
| Setelah aktivasi | Baca berkas melalui fungsi unduhan aplikasi, cocokkan semua nilai dan uji data periode berikutnya. | Bila hasil belum pasti, tiket menuju tim IT. Aktivasi yang sudah terjadi tidak diulang. |

**Apa yang berubah?** Aplikasi menyimpan pilihan penulis CSV untuk ruang kerja itu. Versi baru dipakai setiap kali berkas dibuat. Data sumber tetap utuh dan ketersediaan berkas dihitung dari hasil ekspor.

> Portal mencantumkan periode saat membuat laporan atau mengunduh. Jika rekan sudah mengganti periode, server menolak permintaan lama. Data kampanye tidak dikirim ke model.

<!-- page -->

# Konfirmasi setelah data tersimpan

## 2.2. Formulir internal

Tara menautkan laporan ke percobaan pengiriman milik pelapor. Tanpa acuan langsung, Tara hanya dapat memilih pengiriman jika ada tepat satu nomor berbeda dalam 30 menit terakhir. Bukti berusia lebih dari 24 jam memerlukan tinjauan tim IT.

| Bukti | Arti kejadian | Keputusan |
| --- | --- | --- |
| HTTP 422 dan REQUIRED_TOPIC | Dokumen belum dipilih. Kueri untuk percobaan ini tidak menemukan pengajuan. | Jelaskan isian yang wajib dilengkapi. Tidak ada perubahan atau nomor masalah. |
| HTTP 500 dan SAVED | Pengajuan tersimpan sebelum aplikasi membentuk konfirmasi. | Pertahankan pengajuan. Ulangi kegagalan pada fungsi konfirmasi dengan masukan uji. |

## Menemukan penyebabnya

- Pada **form-1.4**, layanan menyimpan nomor dalam request_id. Tampilan membaca ticket_id sehingga konfirmasi gagal.
- Konektor memastikan lokasi dan isi fungsi sesuai dengan versi yang disetujui. Uji fungsi harus menghasilkan kesalahan yang sama tanpa mengirim formulir lagi.

![Baris yang disorot di tiket menunjukkan bagian fungsi yang berhasil memicu kesalahan.](../output/pdf/assets/penyebab.png)

## Setelah pengembang menyetujui rilis

Operator menjalankan **release-forms** di konsol privat untuk nomor masalah yang benar, dengan rilis **form-1.5** dan acuan perubahan yang sudah disetujui. Sistem menguji kandidat, pengajuan lama dan nomor baru, lalu memastikan jumlah pengajuan tetap sama.

Hanya tiket pengembang yang terkait dan lulus pemeriksaan yang berubah menjadi **Ditutup tim**. Jika salah satu pemeriksaan gagal, transaksi dibatalkan. Catatan petugas atau nomor Jira saja tidak menutup tiket.

<!-- page -->

# Satu masalah, beberapa pelapor

## 2.3. Ruang kerja dan antrean pengembang

Satu ruang latihan dapat menampung hingga 12 orang. Setiap anggota memiliki sesi dan daftar tiket pribadi. Anggota berbagi versi aplikasi dan periode laporan mingguan. Undangan hanya berlaku sekali selama 15 menit.

1. Nomor **TA-** mengidentifikasi tiket seorang pelapor. Server memeriksa sesi dan ruang kerja setiap kali tiket dibaca.
2. Nomor **PB-** menghubungkan laporan dengan ruang kerja, aplikasi, rilis dan penyebab teknis yang sama.
3. Hanya satu operasi aktivasi dapat dicatat untuk masalah itu. Tiket lain yang memenuhi syarat memeriksa hasil operasi bersama.
4. Diagnosis dapat berjalan bersamaan. Saat aktivasi, pekerja memeriksa periode dan sidik data. Hasil yang meragukan masuk ke IT.

![Contoh bukti untuk Tim Aplikasi. Langkah reproduksi, letak kode dan syarat uji menyertai nomor masalah.](../output/pdf/assets/bukti.png)

## Konsol operator dan Jira

Petugas menjalankan **python -m tara.ops** pada server tepercaya. Portal dan model tidak memiliki akses langsung ke perintah konsol.

| Perintah | Penggunaannya | Batas tindakan |
| --- | --- | --- |
| queue | Lihat tiket yang menunggu tim IT atau pengembang. | Membaca antrean tanpa mengubah hasil pemeriksaan. |
| show | Baca tiket TA atau masalah PB. | Untuk PB yang terbuka, bandingkan kode dan hasil uji tanpa mengaktifkan rilis. |
| publish-jira | Pilih nomor masalah dan konfirmasi situs serta proyek tujuan. | Antrean lokal menyimpan laporan teknis tanpa pesan asli. Nomor Jira tampil hanya setelah penerimaan terkonfirmasi. |

> Pengujian menggunakan antrean lokal dan layanan tiruan. Pengiriman ke proyek Jira Cloud belum diverifikasi.

<!-- page -->

# Komponen dan penyimpanan

## 3. Pilihan teknologi

| Komponen | Teknologi dan fungsi | Alasan pemilihan |
| --- | --- | --- |
| Portal | React, TypeScript dan Vite untuk pelaporan, tiket dan aplikasi latihan. | Portal tetap dapat menerima laporan untuk aplikasi lain yang tidak bisa dibuka. |
| API dan pekerja | Python, FastAPI, Pydantic dan Uvicorn. | Validasi, antrean dan pemeriksaan izin tetap berjalan di server. |
| Analisis | DeepSeek V4.1 Flash 1214 melalui OpenRouter. | Respons terstruktur memungkinkan server memeriksa usulan sebelum menjalankan prosedur. |
| Konektor | Modul formulir dan laporan di workapps. | Setiap aplikasi memiliki kontrak fungsi, pemeriksaan, izin dan penanggung jawab sendiri. |
| Data | SQLite dengan koneksi baca saja untuk diagnosis dan transaksi saat mengubah versi. | Satu layanan uji dapat menyimpan bukti dan melanjutkan verifikasi setelah proses dimulai ulang. |
| Integrasi | HTTPX untuk komunikasi Jira Cloud REST API v3. | Pekerja terpisah dapat memeriksa hasil yang meragukan tanpa langsung membuat tiket kedua. |

## 3.1. Pemisahan data

| Berkas | Data utama | Fungsi pemeriksaan |
| --- | --- | --- |
| tara.db | Ruang, undangan, tiket dan masalah. | Kepemilikan, izin sesi, bukti dan operasi bersama. |
| forms.db | Pengajuan, hasil konfirmasi dan rilis aktif. | Memastikan jumlah pengajuan tidak bertambah saat rilis diubah. |
| reports.db | Periode, data sumber, penulis aktif dan kunci operasi. | Memastikan versi yang tepat menghasilkan berkas yang benar. |
| usage.db dan jira.db | Pemakaian model dan antrean teknis di berkas terpisah. | Memeriksa biaya dan status penerimaan laporan. |

## 3.2. Sebelum rilis

Skrip **scripts/release.py** menjalankan uji regresi dari salinan yang akan diunggah. Pengujian memeriksa isi unduhan, perilaku setelah layanan dimulai ulang, kesamaan nomor lama serta pengajuan baru. Jika satu pemeriksaan gagal, proses penyiapan rilis berhenti.

> Pengelola mengendalikan izin tulis melalui WRITE_ENABLED dan dapat menghentikannya dengan STOP_WRITES. Tara hanya dapat mengaktifkan versi yang tersedia dalam aplikasi latihan. Pengembangan kode, peninjauan dan penerbitan rilis baru tetap menjadi tugas manusia.
