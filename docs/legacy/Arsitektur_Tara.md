# Dari keluhan ke keputusan

Tara menerima keluhan web dalam bahasa sehari-hari. Sebelum mengambil tindakan, server memeriksa halaman yang dimaksud, gejala yang dilaporkan, dan izin perusahaan. Pengguna bisa melapor meskipun belum ada prosedur pemulihan untuk masalahnya.

<!-- diagram -->

## Batas kendali

| Bagian | Tanggung jawab |
| --- | --- |
| Pengguna dan aplikasi | Pelapor menulis keluhan. Sesi memasok identitas dan daftar halaman yang boleh dilihat. Formulir di halaman ikut mengirim referensi. Pusat bantuan tetap menerima laporan tanpa referensi. |
| Model melalui OpenRouter | Panggilan pertama mengusulkan maksud dan pemeriksaan. Panggilan kedua menilai bukti terbatas dan mengusulkan tindakan. Respons wajib sesuai skema. Model tidak menerima akses basis data atau kredensial. |
| Server Tara dan aplikasi tujuan | Server memeriksa aturan, menyimpan identitas operasi, dan mengirim paling banyak satu permintaan perubahan per tiket. Aplikasi memeriksa kembali izin serta versi sebelum bertindak. |
| Tim manusia | IT menangani risiko, izin, ketidakjelasan dan hasil gagal. Pengembang menerima bukti kerusakan kode sesuai kepemilikan layanan. Mereka mengubah kode melalui proses pengembangan terpisah. |

> Bila pengiriman terputus, Tara mencari hasil operasi yang sudah dicatat. Dua laporan bersamaan bisa berbagi pemulihan, dengan riwayat pribadi masing-masing.

<!-- page -->

# Menghubungkan situs lain

## Yang berjalan di Railway

Satu layanan FastAPI menyajikan halaman Next.js dan menjalankan pemroses tiket di latar belakang. Situs simulasi, portal bantuan dan antrean staf berbagi proses. Satu volume di /data menyimpan tiga basis data SQLite terpisah.

| Data | Fungsi |
| --- | --- |
| tickets.db | Ruang simulasi, sesi, tiket, jadwal antrean, riwayat, reservasi operasi dan bukti penutupan. |
| application.db | Hak baca, izin tindakan, data sumber, salinan layar, file laporan dan hasil operasi situs simulasi. |
| usage.db | Biaya, token, durasi, status dan cadangan per panggilan model tanpa menyimpan isi permintaan mentah. |

## Konteks dan izin setiap aplikasi

| Situs | Pemeriksaan dan batas tindakan |
| --- | --- |
| Niaga | Proses laporan, perbedaan salinan pesanan, login dan tampilan pembayaran. Hanya proses laporan tertentu dan penyegaran salinan pesanan yang boleh dijalankan. |
| Ruang Kerja | Profil dan cuti hanya dapat dibaca. Masalah yang memerlukan kode diteruskan ke tim pengembang Ruang Kerja. |
| Klaim Biaya | Belum ada integrasi tepercaya. Laporan masuk ke IT tanpa tindakan pada situs. |

## Langkah untuk tim integrasi

1. Hubungkan identitas perusahaan dan pisahkan lingkungan. Tentukan halaman yang boleh dibaca tiap peran, pemilik layanan, serta data yang wajib disamarkan.
2. Daftarkan profil dan buat penghubung ke layanan yang diizinkan. Mulai dengan pemeriksaan hanya-baca. Pesan bebas dari pelapor tidak boleh menentukan alamat layanan atau perintah.
3. Untuk tiap tindakan, tentukan syarat, pemeriksaan versi, pencegahan duplikasi, serta bukti dari sisi pengguna. Uji konflik, pencabutan izin, gangguan model, dan respons hilang sebelum memberi izin.
4. Tetapkan pemantauan, retensi data, pemulihan cadangan, dan jalur bantuan jika seluruh layanan tidak dapat diakses. Uji penggunaan oleh petugas sebelum menghubungkan data perusahaan.

> Saklar WRITE_ENABLED=false menghentikan pemulihan baru. File STOP_WRITES di direktori data bekerja tanpa memulai ulang server. Pemeriksaan tindakan yang sudah terkirim dapat dilanjutkan.
