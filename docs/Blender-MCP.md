# Blender dan Codex

Integrasi lokal di komputer pemilik menggunakan Blender 5.3.1 di drive C dan ekstensi Blender Lab MCP 1.0.3 dari arsip yang diberikan. Blender bersifat opsional untuk Tara. Dua film animasi memakai ilustrasi 2D, HyperFrames dan GSAP.

## Membuka sesi

1. Dari Start di Windows, jalankan **Blender 5.3 + Codex**. Pintasan khusus ini membuka Blender dengan sambungan lokal. Blender yang dibuka seperti biasa tidak otomatis membuka sambungan.
2. Tunggu hingga tampilan adegan siap. Di Codex, gunakan konektor `blender`. Bila daftar konektor belum diperbarui, buka sesi Codex baru setelah Blender siap.
3. Mulai dengan permintaan baca, misalnya “Sebutkan objek di adegan yang aktif.” Pada verifikasi awal, klien menemukan 26 alat dan membaca Cube, Camera serta Light pada adegan awal. Pemeriksaan tersebut tidak mengubah adegan.
4. Tutup Blender saat selesai menggunakan koneksi ini. Hindari menjalankan dua proses penghubung pada alamat yang sama.

## Catatan untuk pemilik komputer

- Pintasan ada di `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Blender 5.3 + Codex.lnk`.
- Program klien ada di `%LOCALAPPDATA%\Blender Foundation\BlenderLab-MCP\venv\Scripts\blender-mcp.exe`. Codex menjalankannya dengan argumen `--transport stdio`.
- Konfigurasi lokal ada di `%USERPROFILE%\.codex\config.toml` pada bagian `[mcp_servers.blender]`. Jembatan Blender mendengarkan di `127.0.0.1:9876`. Pertahankan akses lokal.
- Bila koneksi gagal, periksa pintasan, ekstensi di Blender dan proses yang memakai port tersebut. Jangan membagikan berkas konfigurasi Codex.

Lihat [Blender Lab](https://www.blender.org/lab/mcp-server/) dan [panduan MCP untuk Codex](https://developers.openai.com/codex/mcp/) untuk keterangan produk.
