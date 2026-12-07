# Laporan QA Propfolio

Status: LULUS untuk pengujian fungsi dan layout terbaru. Catatan timeout dari pengujian sebelum rebuild dipertahankan di bagian kestabilan.

## Bukti eksekusi terakhir

Verifikasi 7 Desember 2026 menggunakan Python 3.13.18, Playwright 1.65.3, dan Chromium 159.0.8154.6 pada macOS. Dependency Python tersimpan di `.venv/`, browser di `.cache/ms-playwright/`, dan versinya dicatat di `requirements-dev.txt`. Gunakan `PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright"` saat menjalankan tes browser dari folder proyek.

- `node --test --test-reporter=spec tests/core.test.cjs`: 55 tes, 55 lulus, 0 gagal; exit 0.
- `.venv/bin/python tests/e2e.py`: 21 skenario lulus setelah rebuild layout; exit 0. Navigasi mobile diuji melalui tombol tab bawah. Laporan: `tests/output/e2e-result.json`.
- `.venv/bin/python tests/edge.py`: 7 skenario lulus; exit 0. Laporan terstruktur: `tests/output/edge-result.json`.
- `.venv/bin/python tests/layout.py`: 15 pemeriksaan lulus; exit 0. Mencakup kelima halaman pada lebar 320, 390, 590, 768, 960, 1120, 1440, dan 1920 px; journal kosong; nama firm panjang; nominal maksimum; tombol navigasi minimal 44 × 44 px; dialog pada layar pendek; serta zoom 200%. Laporan: `tests/output/layout-result.json`.
- Pemeriksaan sintaks `node --check` untuk core, storage, view, app, demo, dan tes core; parsing AST untuk server dan kedua tes Python: lulus.
- `.venv/bin/python -m pip check`: tidak ada dependency yang rusak.
- Enam pemeriksaan HTTP lulus: halaman utama dan tiga aset mendapat HTTP 200; `/serve.py` dan `/requirements-dev.txt` mendapat HTTP 404; header `nosniff` tersedia.
- Uji browser menggunakan Chromium dari Playwright, profil terisolasi, data fiktif. Tidak ada error JavaScript browser atau permintaan jaringan eksternal yang teramati.
- Screenshot ringkasan desktop/mobile, daftar akun desktop, transaksi mobile, pengaturan desktop, serta dialog mobile diperiksa langsung. Screenshot layout memakai reduced motion dan tanpa toast agar konten terlihat jelas.
- Seluruh server pengujian yang dijalankan sudah dihentikan. Metadata eksekusi: `tests/output/test-environment.json`.
- Proyek tidak menyediakan konfigurasi lint atau langkah build terpisah.

## Verifikasi tema hitam putih

Palet antarmuka, dua seri grafik, favicon, dan warna browser diperbarui menjadi monokrom. Status memakai label serta variasi latar/batas, termasuk garis putus-putus untuk payout menunggu. Pengujian ulang lulus: 55 tes unit, 21 skenario E2E, 7 skenario validasi, dan 15 pemeriksaan layout.

Audit tambahan memeriksa 17.608 properti warna terhitung pada kelima halaman di lebar 1440 dan 390 px; seluruhnya netral. Pasangan teks yang diperiksa mempunyai kontras minimum 7,43:1. Palet pada hover, fokus, dan dialog juga lulus. Ini merupakan pemeriksaan terarah, bukan audit aksesibilitas menyeluruh. Screenshot ringkasan desktop/mobile diperiksa langsung; laporan: `tests/output/monochrome-result.json`, screenshot: `tests/output/monochrome-overview-1440.png` dan `tests/output/monochrome-overview-390.png`.

## Catatan kestabilan

Sebelum rebuild layout, eksekusi E2E pertama lulus sembilan skenario, lalu timeout 5 detik ketika memuat ulang journal setelah simulasi konflik revisi IndexedDB; halaman masih menampilkan status membuka penyimpanan. Tujuh skenario tambahan tetap lulus. Eksekusi diagnostik berikutnya lulus 21 skenario, diikuti dua eksekusi normal yang juga lulus, tanpa perubahan pada kode aplikasi atau tes. Penyebab timeout belum terkonfirmasi, sehingga hasil ini tidak diklaim sebagai perbaikan bug. Screenshot dan teks kegagalan awal dipertahankan di `tests/output/failure.png` dan `tests/output/failure-state.txt`.

Saat rebuild, pengujian layout menemukan nominal maksimum melewati kolom metrik pada lebar 320 px. Ukuran angka panjang disesuaikan dan seluruh 15 pemeriksaan layout kemudian lulus; nilai uang tetap ditampilkan lengkap.

## Cakupan

Perhitungan integer USD cents; harga pembelian dan biaya tambahan; beberapa payout diterima/menunggu; perhitungan hasil bersih dan ROI; agregasi berdasarkan total biaya, bukan rata-rata persentase; akun gagal dan ditutup tetap dihitung; ROI biaya nol tidak terdefinisi; balik modal; filter; tanggal, tahun kabisat, dan batas bulan di beberapa timezone.

Form create/edit/delete akun, biaya dan payout; status; pencarian; detail akun; catatan dianggap teks (HTML tidak dieksekusi); penyimpanan dan lampiran setelah reload; konflik nomor revisi tab; ekspor dan impor exact round-trip; pembatalan konfirmasi; backup rusak tidak mengubah data; bukti unduhan identik dengan file asli; mode contoh tidak menyimpan atau menimpa data; mode contoh menolak edit; historis 12 bulan; input desimal invalid; tanggal pembelian masa depan; lampiran tipe tidak didukung; dialog Escape dan pengembalian fokus.

Seluruh halaman diperiksa terhadap document overflow di viewport 390, 768, dan 1440 px. Ringkasan juga diuji di 320, 375, 590, 820, 900, 1024, dan 1280 px. Form tambah akun dan navigasi dijalankan pada viewport 390 px.

## Temuan yang diperbaiki

Validasi lampiran backup semula menerima Base64 kosong, padding salah, tambahan sesudah koma, dan file satu byte melewati batas 5 MiB. Tes regresi mereproduksi keempat kegagalan. Validator sekarang membaca seluruh payload, memeriksa hasil decode nonkosong, batas byte sebenarnya, serta canonical Base64. Semua regresi lulus tanpa mengubah tes supaya lolos.

## Batas verifikasi

Safari, Firefox, dan perangkat HP fisik belum diuji. Pengujian mobile memakai emulasi viewport Chromium. Pemeriksaan visual mencakup tampilan representatif; ini bukan audit aksesibilitas menyeluruh. Pengukuran overflow browser lulus.

Lampiran diperlakukan sebagai file yang diunduh, bukan dipratinjau sebagai HTML. Validasi MIME/Base64/ukuran bukan pemindai malware atau pemeriksa struktur dokumen mendalam.

Screenshot:
- `tests/output/desktop-empty.png`
- `tests/output/layout-overview-1440.png`
- `tests/output/layout-overview-390.png`
- `tests/output/layout-accounts-1440.png`
- `tests/output/layout-activity-390.png`
- `tests/output/layout-settings-1440.png`
- `tests/output/layout-form-mobile.png`

Data pada screenshot mode contoh diberi label ilustrasi dan bukan data finansial pengguna.
