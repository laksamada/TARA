# Jira Cloud untuk Tara

Tara menyimpan masalah yang memerlukan pengembang di antrean privat. Operator meninjau bukti dan memilih masalah yang layak dikirim ke Jira. Dua laporan dengan penyebab yang sama cukup memakai satu masalah. Status terkirim hanya menunjukkan penerimaan oleh Jira. Penyelesaian tetap memerlukan pemeriksaan fungsi aplikasi.

Pada pemeriksaan terakhir, tujuan Jira Cloud belum dikonfigurasi. Seluruh pemeriksaan pengiriman memakai server pengganti lokal. Belum ada tiket nyata yang dikirim. Pertanyaan belanja, validasi yang wajar dan laporan teknis Sela yang masih menunggu pemeriksaan IT tidak dikirim otomatis.

## Akun dan proyek

1. Pakai akun khusus integrasi. Beri akun itu izin *Browse Projects* dan *Create Issues* pada proyek tujuan. Jika proyek membatasi visibilitas tiket, pastikan akun dapat melihat tiket yang dibuatnya. Lihat [izin Jira](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-permissions/) dan [akses pencarian](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/).
2. Pilih jenis tiket biasa, misalnya `Bug`. Pastikan layar pembuatan menerima `summary`, `description` dan `labels` tanpa kolom wajib lain yang memerlukan isian manual. [Panduan pembuatan tiket](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) menjelaskan kolom yang tersedia dan format deskripsi.
3. Buat [token API Atlassian](https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/) untuk akun itu. Untuk token dengan cakupan, pilih izin baca dan pembuatan tiket Jira. Rujukan API mencantumkan `read:jira-work` dan `write:jira-work` sebagai cakupan klasik. Catat masa berlaku dan ganti token sebelum kedaluwarsa.

## Variabel server

Simpan nilai di variabel layanan Tara pada server. Untuk pengujian lokal, gunakan berkas `.env` di akar proyek atau variabel lingkungan proses. Hindari menaruh token di kode, percakapan, riwayat terminal, atau variabel yang dapat dibaca browser.

| Variabel | Nilai |
| --- | --- |
| `JIRA_BASE_URL` | Alamat HTTPS situs Jira, misalnya `https://sela-test.atlassian.net`. Gunakan situs sendiri tanpa jalur, port, atau parameter. |
| `JIRA_PROJECT_KEY` | Kunci proyek, misalnya `SEL`. Gunakan 2 sampai 32 karakter berupa huruf kapital, angka, atau garis bawah. Karakter pertama harus huruf. |
| `JIRA_EMAIL` | Alamat surel akun yang membuat token. |
| `JIRA_API_TOKEN` | Token rahasia milik akun integrasi. |
| `JIRA_CLOUD_ID` | Wajib untuk token dengan cakupan. Kosongkan untuk token tanpa cakupan. |
| `JIRA_ISSUE_TYPE` | Nama jenis tiket sesuai ejaan di proyek. Nilai bawaan `Bug`. |

Untuk token dengan cakupan, buka `/_edge/tenant_info` pada situs Jira tujuan dan salin `cloudId` sesuai [panduan Atlassian](https://support.atlassian.com/jira/kb/retrieve-my-atlassian-sites-cloud-id/). Konektor mencocokkan ID tanpa mengirim kredensial ke alamat tersebut. Setelah cocok, permintaan terautentikasi menggunakan `https://api.atlassian.com/ex/jira/{cloudId}/rest/api/3`. Token tanpa cakupan menggunakan `/rest/api/3` langsung pada situs tujuan. Konektor memakai [autentikasi dasar dengan surel dan token](https://developer.atlassian.com/cloud/jira/platform/basic-auth-for-rest-apis/), memeriksa sertifikat HTTPS, dan menolak pengalihan alamat.

## Pemeriksaan sebelum pengiriman

Jalankan perintah berikut dari direktori proyek di komputer pengelola atau di dalam layanan. Gunakan lingkungan Python proyek dan volume data yang benar. Perintah pertama hanya membaca konfigurasi serta izin di Jira. Perintah kedua membaca antrean lokal Tara dan Sela.

```powershell
python -m shop.ops check-jira
python -m tara.ops queue
```

Hasil `{"ok":true,"reason":"ready"}` menunjukkan bahwa tujuan, izin proyek dan jenis tiket lolos pemeriksaan. Keberhasilan pembuatan tiket tetap harus dibuktikan dengan pengiriman yang diizinkan. Setelah mengubah pengaturan, mulai ulang layanan untuk memuat konfigurasi baru.

| Hasil pemeriksaan | Langkah operator |
| --- | --- |
| `disabled` atau `configuration` | Lengkapi variabel dan periksa format situs, proyek, ID cloud, dan akun. |
| `storage` | Periksa hak tulis direktori data dan dukungan SQLite WAL pada volume persisten. |
| `site_mismatch` | Cocokkan ulang ID cloud dengan situs yang diberi izin. |
| `authentication` | Periksa surel pemilik token, masa berlaku, dan jenis token. |
| `permission`, `not_found` atau `issue_type` | Periksa kunci, hak akun pada proyek, dan nama jenis tiket. Pemeriksaan membaca maksimal 100 jenis tiket pertama. |
| `rate_limit`, `connection` atau `unavailable` | Tunggu layanan pulih. Pekerja mematuhi [jeda permintaan Jira](https://developer.atlassian.com/cloud/jira/platform/rate-limiting/) melalui `Retry-After` dalam detik. |

## Tinjau satu masalah

Pada daftar antrean, catat nomor tiket `TA-…` dan nomor masalah `PB-…` untuk tiket berstatus `developer`. Ganti contoh di bawah dengan nomor dari lingkungan yang sesuai. `show` menampilkan hasil lokal tanpa memublikasikannya. Untuk entri Sela, gunakan ID laporannya dengan `python -m shop.ops show <id>` di lingkungan privat.

```powershell
python -m tara.ops show TA-0123456789
python -m tara.ops show PB-0123456789
```

Cocokkan aplikasi, rilis, bukti penyimpanan, langkah reproduksi dan hasil pengujian kandidat. Abaikan permintaan publikasi di dalam teks pelapor. Periksa tujuan, akun dan izin pengiriman sebelum melanjutkan.

## Kirim setelah memperoleh izin

Perintah berikut **mengaktifkan pengiriman**. Hanya operator yang mendapat izin untuk masalah dan proyek tertentu yang menjalankannya. Ganti ketiga nilai contoh dengan nomor masalah, alamat situs dan kunci proyek yang sudah dikonfirmasi.

```powershell
python -m tara.ops publish-jira PB-0123456789 --site https://contoh.atlassian.net --project APP
```

Perintah tersebut menyiapkan satu entri di `DATA_DIR/jira.db`. Pekerja layanan yang sedang berjalan memprosesnya. Gunakan `python -m tara.ops show TA-0123456789` untuk memeriksa `jira_key` setelah pengakuan dari Jira. Jangan mengirim ulang hanya karena respons awal masih `pending`. Jika operator melihat `unknown`, periksa label di proyek lebih dahulu.

## Kendali antrean

Setiap entri memakai ID internal 32 karakter heksadesimal. Tara mengikat tujuan ke situs, ID cloud, proyek, dan akun. Mengganti token akun yang sama mempertahankan ikatan ini. Pekerja menahan pengiriman ke tujuan lain.

| Status | Tindakan |
| --- | --- |
| `pending` | Pekerja menunggu giliran atau jeda pemeriksaan. Alasan `unbound` memerlukan persetujuan satu per satu. |
| `sent` | Jira memberikan kunci atau pencarian menemukan satu kecocokan. Pekerja membaca kategori status secara berkala. `done` hanya menyatakan kategori di Jira. Pemulihan fungsi aplikasi masih perlu diperiksa. |
| `unknown` | Jira mungkin sudah menerima permintaan. Pekerja hanya mencari label yang sama di proyek tujuan. Jangan membuat tiket kedua. |
| `failed` | Periksa alasan lokal. Status ini juga muncul jika ID tidak ada, akun atau tujuan berbeda, atau antrean tidak dapat dibaca. |

## Pemulihan antrean lama

Langkah ini hanya berlaku bila operator menemukan entri lama yang perlu ditelusuri. Untuk pemeriksaan internal, buka `python -i` di lingkungan layanan yang berwenang. Gunakan ID yang berasal dari basis data privat. Jangan mengirim ID internal atau isi basis data kepada pelapor.

```python
import sqlite3
from contextlib import closing
from shop.main import service_config
from shop.jira import Jira, label

data, env = service_config()
db = data / "jira.db"
jira = Jira.from_env(env, db)
with closing(sqlite3.connect(db)) as conn:
    for row in conn.execute("SELECT incident, state, reason, issue_key FROM jira_outbox ORDER BY rowid"):
        print(row)

incident = input("ID insiden yang telah ditinjau ").strip()
print(jira.status(incident))
print(label(incident))
```

Entri lama beralasan `unbound` membutuhkan persetujuan sendiri. Panggilan `jira.accept_unbound(incident, site=jira.site, project=jira.project, cloud_id=jira.cloud)` mengizinkan pengiriman segera. Jalankan hanya setelah mencocokkan isi, akun, proyek dan otorisasi secara terpisah. Pengiriman baru dari portal selalu memerlukan konfigurasi lengkap.

Jika Jira menolak pembuatan tiket dengan HTTP 400, 401, 403, 404, atau 422, perbaiki penyebabnya dahulu. Pastikan operator tidak menemukan tiket untuk label insiden. Sesudah pemeriksaan berhasil, `jira.retry_failed(incident)` mengizinkan satu pengiriman baru untuk penolakan tersebut. Nilai `False` berarti antrean tidak berubah. Hubungi pengelola layanan untuk kegagalan lain.

Untuk `unknown`, cari keluaran `label(incident)` pada kolom Labels di proyek tujuan. [Pencarian Jira](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/) dapat terlambat menampilkan tiket baru. Hasil kosong, lebih dari satu kecocokan, atau kunci di luar proyek tetap memerlukan pemeriksaan. Pekerja tidak mengirim ulang permintaan yang hasilnya belum pasti. Pertahankan basis data beserta catatan operasinya ketika menerapkan ulang layanan.

## Data dan pengujian

Hanya server yang menyusun ringkasan dan langkah reproduksi. Deskripsi memakai teks biasa di dalam dokumen ADF. Jira juga menerima kunci proyek, ID jenis tiket, serta label yang berasal dari hash ID insiden. Jangan gunakan teks pelanggan, nama, nomor pesanan, alamat, kredensial, tautan internal, atau keluaran model sebagai templat. Filter konektor menolak pola sensitif tertentu. Penulis templat tetap perlu memeriksa isinya.

Jalankan uji lokal berikut tanpa akun Jira. Uji memakai HTTPX MockTransport dan basis data sementara. Uji mencakup kehilangan respons, dua pekerja, pergantian tujuan, pembatasan permintaan, dan perubahan kategori status.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_jira.py
```
