# Laporan QA Propfolio

Status: LULUS untuk fungsi yang diuji. Aplikasi dapat digunakan secara lokal.

## Bukti eksekusi terakhir

- `node --test --test-reporter=spec tests/core.test.cjs`: 55 tes, 55 lulus, 0 gagal; exit 0.
- `python3 tests/e2e.py`: 21 skenario lulus; exit 0. Laporan terstruktur: `tests/output/e2e-result.json`.
- `python3 tests/edge.py`: 7 skenario lulus; exit 0. Laporan terstruktur: `tests/output/edge-result.json`.
- Pemeriksaan sintaks `node --check` untuk core, storage, view, app, dan demo: exit 0.
- Server http://127.0.0.1:8787/: HTTP 200.
- File internal /serve.py tidak dilayani web: HTTP 404.
- Uji browser menggunakan Chromium dari Playwright, profil terisolasi, data fiktif. Tidak ada error JavaScript browser atau permintaan jaringan eksternal yang teramati.

## Cakupan

Perhitungan integer USD cents; harga pembelian dan biaya tambahan; beberapa payout diterima/menunggu; perhitungan hasil bersih dan ROI; agregasi berdasarkan total biaya, bukan rata-rata persentase; akun gagal dan ditutup tetap dihitung; ROI biaya nol tidak terdefinisi; balik modal; filter; tanggal, tahun kabisat, dan batas bulan di beberapa timezone.

Form create/edit/delete akun, biaya dan payout; status; pencarian; detail akun; catatan dianggap teks (HTML tidak dieksekusi); penyimpanan dan lampiran setelah reload; konflik nomor revisi tab; ekspor dan impor exact round-trip; pembatalan konfirmasi; backup rusak tidak mengubah data; bukti unduhan identik dengan file asli; mode contoh tidak menyimpan atau menimpa data; mode contoh menolak edit; historis 12 bulan; input desimal invalid; tanggal pembelian masa depan; lampiran tipe tidak didukung; dialog Escape dan pengembalian fokus.

Seluruh halaman diperiksa terhadap document overflow di viewport 390, 768, dan 1440 px. Ringkasan juga diuji di 320, 375, 590, 820, 900, 1024, dan 1280 px. Form tambah akun dan navigasi dijalankan pada viewport 390 px.

## Temuan yang diperbaiki

Validasi lampiran backup semula menerima Base64 kosong, padding salah, tambahan sesudah koma, dan file satu byte melewati batas 5 MiB. Tes regresi mereproduksi keempat kegagalan. Validator sekarang membaca seluruh payload, memeriksa hasil decode nonkosong, batas byte sebenarnya, serta canonical Base64. Semua regresi lulus tanpa mengubah tes supaya lolos.

## Batas verifikasi

Safari, Firefox, dan perangkat HP fisik belum diuji. Pengujian mobile memakai emulasi viewport Chromium. Screenshot dibuat, tetapi layanan analisis visual mengembalikan HTTP 403; tidak ada klaim pemeriksaan estetika visual berhasil. Pengukuran overflow browser tetap lulus.

Lampiran diperlakukan sebagai file yang diunduh, bukan dipratinjau sebagai HTML. Validasi MIME/Base64/ukuran bukan pemindai malware atau pemeriksa struktur dokumen mendalam.

Screenshot:
- `tests/output/desktop-empty.png`
- `tests/output/desktop-demo-final.png`
- `tests/output/mobile-demo-final.png`

Data pada screenshot mode contoh diberi label ilustrasi dan bukan data finansial pengguna.
