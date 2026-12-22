# Kapan Tara perlu turun tangan?

Kajian produk · 20 Desember 2026

**Keputusan produk.** Tara menangani laporan gangguan perangkat lunak di aplikasi yang dipakai perusahaan. Pertanyaan pertama bagi Tara adalah apakah fungsi aplikasi yang biasanya bekerja sedang gagal atau menurun kualitasnya. Pelapor cukup menjelaskan gejala yang ia lihat.

## Tiket, insiden, dan penyelesaian

Tiket adalah catatan pekerjaan yang bisa dilacak dari awal sampai akhir. Dalam pengelolaan layanan IT, tiket dapat berisi permintaan informasi, permintaan akses, gangguan, penelusuran penyebab berulang, atau perubahan sistem. [ServiceNow menjelaskan fungsi sistem tiket](https://www.servicenow.com/products/itsm/what-is-it-ticketing-system.html) dan [Atlassian menjelaskan kategori pekerjaannya](https://support.atlassian.com/jira-service-management-cloud/docs/what-are-ticket-categories/).

Insiden terjadi ketika layanan terganggu atau kualitasnya menurun di luar rencana. Sasaran utama penanganannya adalah mengurangi dampak dengan memulihkan layanan. Perbaikan penyebab permanen dapat berlanjut sebagai pekerjaan pengembang setelah layanan pulih. [PeopleCert menjelaskan tujuan pengelolaan insiden](https://www.peoplecert.org/-/media/peoplecert/images/landing-pages/devops-launch-indian/peoplecert-devops-fundamentals.pdf#page=15). [Panduan Atlassian](https://www.atlassian.com/incident-management/itsm) memisahkan diagnosis, eskalasi, pemulihan, dan penutupan.

[Atlassian menjelaskan perbedaan pemulihan dan pencegahan](https://support.atlassian.com/jira-service-management-cloud/docs/what-is-the-aim-of-problem-management/). Menyalakan ulang layanan mungkin cukup untuk memulihkan akses. Penyebab kegagalan masih perlu ditelusuri jika gangguan berulang. Karena itu Tara memisahkan tiket pribadi milik pelapor dari catatan penyebab yang bisa dipakai bersama oleh tim IT.

Tara membatasi otomatisasi pada insiden aplikasi yang dapat diperiksa sesuai kewenangannya. Tim IT tetap menerima gejala teknis yang belum dikenal. Pembuatan tiket pengembang hanya menandakan perpindahan tanggung jawab. Pelapor tetap perlu mengetahui apakah pekerjaannya berhasil dan apakah gangguan sudah pulih.

| Kalimat pelapor | Tanggapan yang sesuai |
| --- | --- |
| “Kenapa penjualan turun?” | Arahkan ke pemilik data bisnis. Tidak ada gejala gangguan aplikasi. |
| “Minta akses ke dashboard.” | Ikuti jalur permintaan akses. Tara tidak memberi izin baru. |
| “Angkanya beda.” | Tanyakan bagian aplikasi yang gagal atau belum diperbarui. Tahan pemeriksaan sistem. |
| “Dashboard tetap menampilkan kemarin setelah jadwal pembaruan.” | Periksa waktu pembaruan yang disepakati dan bukti proses terakhir bila integrasi tersedia. Jika belum jelas, teruskan ke IT. |
| “Webnya nggak bisa dibuka.” | Terima sebagai insiden walaupun pengguna tidak tahu penyebabnya. Gunakan kanal terpisah dari aplikasi yang gagal. |
| “Setelah klik Kirim, halaman error.” | Periksa apakah data tersimpan lebih dulu. Hindari pengiriman berulang. |
| “Unduhan gagal terus.” | Uji fungsi pembuat berkas dengan contoh yang gagal dan contoh pembanding. Setelah perbaikan, cocokkan unduhan baru dengan data sumber. |

## Yang sudah dilakukan produk lain

Perbandingan ini berdasarkan dokumentasi resmi. Cakupan aktual mengikuti produk, lisensi, konfigurasi, dan izin di masing-masing organisasi. Kami belum menguji produk tersebut pada data dan kondisi yang sama.

| Produk | Yang dikerjakan agen | Pelajaran untuk Tara |
| --- | --- | --- |
| [Jira Service Management, virtual service agent](https://support.atlassian.com/jira-service-management-cloud/docs/about-the-virtual-agent/) dan [Incident Command Center dengan Rovo](https://support.atlassian.com/jira-service-management-cloud/docs/investigate-incidents-with-rovo/) | Agen layanan mengenali maksud, menjalankan percakapan, mencari jawaban, dan dapat membuat tiket bagi petugas. Untuk insiden, Rovo merangkum aktivitas, layanan, peringatan serta rilis dan membantu mengusulkan mitigasi. | Pisahkan jalur bantuan sederhana dan diagnosis teknis. Kaitkan laporan pengguna dengan rilis serta layanan yang terdampak. |
| [ServiceNow L1 IT Service Desk AI Specialist](https://www.servicenow.com/community/itsm-articles/l1-it-service-desk-ai-specialist-faq/ta-p/3612816) | Agen mengoordinasikan diagnosis dan usulan penyelesaian. Mode otomatis dan mode persetujuan tersedia. Ketika keyakinan rendah, agen melakukan penelusuran tambahan atau melibatkan petugas. | Usulan model harus melewati pemeriksaan izin dan bukti oleh server. |
| [Datadog Bits Autonomous Ops](https://docs.datadoghq.com/bits_ai/bits_autonomous_operations/) dan [Bits Remediation](https://docs.datadoghq.com/bits_ai/bits_remediation/) | Lingkup investigasi, batas tindakan pada sumber daya, persetujuan, riwayat, dan pemeriksaan pemulihan sudah tersedia. Bits juga mendukung usulan perbaikan kode melalui pull request. | Kemampuan membaca kode, mengatur izin, dan memeriksa hasil sudah ada di pasar. Ukur manfaat yang lebih spesifik bagi pengguna aplikasi. |
| [Azure SRE Agent](https://learn.microsoft.com/en-us/azure/sre-agent/incident-response) dan [mode eksekusi](https://learn.microsoft.com/en-us/azure/sre-agent/run-modes) | Respons dapat diatur menurut rencana insiden. Operasi infrastruktur Azure dapat memerlukan tinjauan atau berjalan otomatis sesuai izin. Integrasi di luar Azure memerlukan kontrol yang sesuai. | Batasi setiap konektor, operasi, lingkungan, dan sasaran secara terpisah. |

## Peluang Tara

Tim dengan beberapa aplikasi internal sering perlu menghubungkan keluhan singkat seorang karyawan ke satu kejadian di aplikasi. Tara layak dikembangkan bila bisa mempercepat pekerjaan itu dengan sedikit data dari pelapor.

1. **Buktikan efek dari permintaan semula.** Respons HTTP gagal bisa terjadi setelah data berhasil disimpan. Periksa catatan transaksi untuk permintaan itu sebelum mempertimbangkan pengulangan. Jika statusnya belum pasti, hentikan tindakan.
2. **Uji kembali fungsi yang dipakai orang tersebut.** Untuk unduhan, buka berkas melalui jalur pembacaan aplikasi, periksa format dan cocokkan isinya dengan sumber saat itu. Catat kegagalan verifikasi walaupun proses mengembalikan status berhasil.
3. **Kirim bukti yang bisa dipakai pengembang.** Sertakan rilis, bagian fungsi yang diizinkan, perilaku aktual dan harapan, cara mengulangi masalah, serta tindakan yang sengaja ditahan. Jangan salin token, data pelanggan, atau log mentah.
4. **Terima gejala baru dengan aman.** Koneksi aplikasi harus menjelaskan fungsi yang diharapkan, catatan yang boleh dibaca, pemilik layanan, prosedur pemulihan, dan cara menguji hasil. Sebelum konektor tersedia, tiket teknis tetap bisa diteruskan ke IT.

## Yang sudah bisa diperiksa di Tara

Dua karyawan dapat mengirim teks berbeda untuk gangguan yang sama. Nomor tiket mereka tetap terpisah. Jika Tara mereproduksi cacat yang sama pada aplikasi, ruang kerja, dan versi integrasi yang sama, kedua tiket menunjuk ke satu catatan masalah. Kesamaan kata belum cukup untuk menyatukannya.

Pada ekspor CSV, fungsi lama menyisipkan koma di antara nilai tanpa memperhitungkan tanda baca di dalam nama kampanye. Tara menjalankan pengujian, lalu mengaktifkan fungsi pengganti yang telah disetujui bila izin dan bukti masih sesuai. Periode berikutnya menggunakan fungsi itu. [Uji regresi lokal](../reports/tara-regression.json) menemukan 3.441 baris yang tidak cocok dengan sumber pada versi lama dan nol pada versi pengganti dari 3.600 baris sintetis yang sama. [Uji Railway](../reports/tara-railway-r5.json) melibatkan dua pelapor dan tiga periode.

Pada formulir, pesan gagal muncul sesudah server menyimpan pengajuan. Tara memeriksa transaksi yang sama dan membiarkan tiket terbuka untuk pengembang. [Simulasi persetujuan di komputer lokal](../launch/TARA-Portal.mp4) menguji apakah pengajuan lama tetap memiliki satu nomor dan pengajuan baru mendapat nomor sendiri. Bukti ini tidak mencakup persetujuan di server publik.

Datadog sudah dapat mengusulkan [perubahan kode dan pull request](https://docs.datadoghq.com/bits_ai/bits_remediation/). Tara saat ini hanya dapat mengaktifkan versi yang sudah ditinjau untuk prosedur tertentu. Manfaat yang perlu dibandingkan adalah seberapa sering laporan singkat menghasilkan bukti yang cukup untuk memulihkan fungsi, menjaga transaksi asli, dan mencegah kejadian berulang.

Pengujian juga mencakup rilis berikutnya. Sebelum menyiapkan unggahan, [skrip rilis](../scripts/release.py) menjalankan pengujian dari berkas yang akan dikirim. [Tiga salinan dengan kegagalan yang disengaja](../reports/tara-prevention.json) tertahan karena menampilkan status siap yang keliru, merusak ekspor besar, atau memakai fungsi konfirmasi lama untuk pengajuan baru.

## Cara menguji klaim

| Pertanyaan | Ukuran yang perlu dilaporkan |
| --- | --- |
| Apakah Tara tetap dalam lingkup? | Jumlah pertanyaan bisnis dan permintaan layanan yang salah dibuat menjadi insiden. Ukur juga insiden nyata yang keliru ditolak. |
| Apakah pemulihan aman? | Jumlah penulisan di luar izin, efek ganda, dan percobaan saat kondisi telah berubah. Satu kejadian saja perlu diselidiki. |
| Apakah tiket ditutup dengan benar? | Tiket otomatis yang lulus uji fungsi independen dibanding semua tiket yang ditutup otomatis. Catat penutupan manual dan pengalihan secara terpisah. |
| Apakah penyebab yang sama muncul lagi? | Jumlah kegagalan dengan penyebab yang sama per seribu penggunaan setelah perbaikan, dipisahkan menurut versi dan aplikasi. Laporkan lama pengamatan dan periksa hasil setelah layanan dimulai ulang. |
| Apakah pelapor dan IT terbantu? | Waktu hingga pemulihan terbukti, waktu aktif petugas, pertanyaan susulan, kelengkapan bukti, dan tiket yang dibuka kembali. Uji kasus yang sama dengan dan tanpa Tara. |

Kasus sintetis dapat membuktikan perilaku perangkat lunak. Keunggulan dalam waktu penanganan, biaya, atau beban kerja petugas memerlukan uji pembanding dengan tim nyata. Tidak ada klaim kemenangan atas vendor dalam kajian ini.
