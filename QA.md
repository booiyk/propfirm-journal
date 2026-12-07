# Laporan QA Propfolio

Status: hasil terbaru ada pada bagian pertama; bagian audit dan rebuild setelahnya merupakan riwayat. Safari asli terverifikasi sebagian; batas pemilih file/unduhan native, perangkat fisik, pembaca layar, dan hosting tetap berlaku.

## Safari asli dan kegagalan baca lampiran — 7 Desember 2026

Safari 27.0.1 memverifikasi 11 fungsi dalam dua tahap dengan fixture fiktif pada sesi otomatis terisolasi: membuka journal kosong, fokus/Escape dialog, tambah/edit akun dan payout, perhitungan biaya/ROI, persistensi setelah reload, isi Blob bukti dan JSON backup, perubahan bulan tanpa mengganti kontrol, batal/konfirmasi impor, navigasi, serta mode contoh yang tidak menimpa journal. Lima fungsi diperiksa pada tahap awal dan enam pada sesi baru dengan fixture setara; ini bukan satu eksekusi penuh tanpa kegagalan. Tidak ada file aplikasi yang diubah sebagai hasil pengujian native tersebut.

SafariDriver memilih file, tetapi kontrol `FileReader` terpisah gagal `NotReadableError` pada path proyek maupun sementara. Byte yang sama berhasil dibaca melalui `File`/`DataTransfer` API, yang dipakai untuk pengujian fungsi lampiran/impor selanjutnya. Ini belum membuktikan bug aplikasi atau kegagalan pemilih file manual. Klik unduhan OS ditahan; hanya isi Blob/JSON, byte, MIME, dan nama file yang diverifikasi, bukan penyimpanan file ke disk. Ringkasan dan sumber bukti: `tests/output/safari-native-summary.json`; laporan lokal dikecualikan dari Git. Seluruh sesi, driver, dan server pengujian telah ditutup. Langkah manual yang tersisa ada di `OPERATIONS.md`.

`tests/edge.py` menambahkan regresi dengan kegagalan `FileReader` yang disengaja: pesan gagal baca harus tampil, data dan revisi harus identik, isian tetap tersedia, dan tombol simpan kembali aktif. Suite edge terbaru lulus 8/8 pada Chromium, Firefox, dan Playwright WebKit (24 pemeriksaan total), termasuk simpan ulang setelah error. Bukti lokal: `tests/output/unreadable-file-regression.json`; server pengujian sudah dihentikan. Parsing sintaks Python dan `git diff --check` lulus; konfigurasi lint/build terpisah tidak tersedia. Suite lain tidak diulang karena tidak ada perubahan kode aplikasi. Kasus ini memeriksa penanganan error aplikasi; hasilnya tidak menggantikan uji pemilih file Safari manual.

## Perbaikan audit lanjutan — 7 Desember 2026

Tes unit lulus 76/76. Delapan suite browser mencakup 114 pemeriksaan pada Chromium dan Firefox, serta 113 pada WebKit: E2E 22/22/21, edge 7, layout 15, reliability 23, startup 24 siklus, sinkronisasi 11, data legacy 7, dan aksesibilitas otomatis 5. Regresi keyboard per karakter ditambahkan khusus input native Chromium dan fallback teks Firefox; WebKit tetap menguji perubahan bulan lewat pemilihan nilai. Masing-masing suite telah lulus pada Chromium, Firefox, dan Playwright WebKit; suite yang terdampak perubahan terakhir diuji ulang secara terarah. Hasil ini bukan klaim satu eksekusi penuh tanpa kegagalan sebelumnya. Log per-engine dan laporan tindak lanjut berada di `tests/output/`; workflow mengulangi seluruh suite pada ketiga engine sebelum deployment.

Perbaikan dan bukti regresi:

- Form, konfirmasi hapus, dan impor mempertahankan snapshot serta revisi asal. Pembacaan tab lain yang tertunda tidak boleh mengganti data ketika dialog terbuka, menimpa hasil simpan, atau masuk ke mode contoh. Refresh diantrekan dan dijalankan setelah dialog ditutup. Scope akun/firm yang tidak ada lagi dibersihkan dan pagination direset.
- Data lama yang valid secara struktur tetap terbuka bila aturan tanggal/signature baru menandainya. Panel perhatian menunjukkan baris bermasalah; data dan lampiran asal tidak dihapus. Perubahan baru tetap ketat, sedangkan pengecualian hanya berlaku pada nilai lama yang persis sama. Tes mencakup perpindahan zona waktu.
- Journal dengan 17 lampiran maksimum dapat dikurangi bertahap 17 → 16 → 15 → 14 sampai backup kembali di bawah 100 MiB. Jumlah akun tetap 17; setiap penyimpanan mengurangi ukuran, menaikkan revisi, dan mempertahankan lampiran lain. Pertumbuhan, penyimpanan tanpa pengurangan di atas batas, serta konflik revisi tetap ditolak secara atomik.
- Salinan mentah mempertahankan record asli beserta revisinya, termasuk saat startup gagal karena struktur rusak. Format ini ditandai `PropfolioRecovery`, ditolak sebagai impor normal, dan tidak menghapus pengingat backup. Lampiran legacy yang tidak cocok signature tidak ditawarkan sebagai unduhan dokumen normal.
- Firefox memakai fallback teks untuk input bulan; nilai bulan lengkap kini diterapkan saat input. Perubahan bulan hanya memperbarui grafik dan tabel agar kontrol native tidak dibuat ulang setiap digit; identitas input, fokus, periode, dan angka akhir diuji dengan ketikan keyboard. Fokus dialog dikembalikan ke pemicunya secara eksplisit, termasuk di WebKit. Tidak ada pelonggaran assertion untuk kedua bug aplikasi tersebut.
- Pemeriksaan aksesibilitas otomatis mencakup skip link, landmark/heading, nama kontrol dan ID unik, fokus dialog, traversal keyboard mobile, serta sentuhan sintetis. WebKit pada macOS memakai Option+Tab sesuai navigasi kontrol bawaannya. Profil tes Firefox menjawab permintaan izin penyimpanan melalui preferensi pengujian Mozilla; aplikasi tetap membaca keputusan browser sebenarnya.
- CI menguji pull request tanpa deployment, memisahkan packaging dari tes, menunggu required check agregat, dan menyimpan diagnostik fixture selama tujuh hari. Artefak publik tetap delapan aset aplikasi ditambah `.nojekyll`. Aktivasi branch protection dan keberhasilan deployment diperiksa terpisah melalui GitHub API setelah push.

Run CI pertama untuk `b5eb90d` meluluskan seluruh suite Chromium/Firefox, tetapi WebKit gagal diluncurkan karena library sistem Ubuntu belum tersedia; required check menggagalkan packaging dan deployment sebagaimana mestinya. Workflow kemudian menambahkan `playwright install-deps webkit` khusus runner Linux sekali pakai. Pengunggah diagnostik dipin ke rilis resmi dengan runtime Node24 untuk menghapus peringatan runtime lama. Ini tidak memasang paket sistem pada komputer pengguna.

Panel perhatian data lama diperiksa secara visual pada 1440 px dan 390 px; teks/tombol tetap terbaca dengan tema monokrom dan tanpa overflow dokumen. Lima pemeriksaan HTTP GET/HEAD serta penolakan source pengembang lulus; header lokal dan panjang konten sesuai. Bukti: `tests/output/maintenance-1440.png`, `maintenance-390.png`, dan `final-http-check.json`.

Tidak ada dependency aplikasi baru. Tidak tersedia konfigurasi lint atau langkah build terpisah; pemeriksaan sintaks JavaScript/Python, dependensi Python, whitelist artefak, dan `git diff --check` digunakan bersama pengujian perilaku. Runner menghentikan server localhost dan proses browser miliknya sendiri. Detail prosedur operasional dan keputusan lisensi/domain yang masih diperlukan ada di `OPERATIONS.md`.

## Hasil audit dan perbaikan — 7 Desember 2026

Pemeriksaan akhir lokal selesai pukul 15.50 WIB. `node --test --test-reporter=spec tests/core.test.cjs` lulus 66/66; `tests/run_browser.py` lulus kelima suite dengan total 90 pemeriksaan: E2E 21, edge 7, layout 15, reliability 23, dan startup 24 siklus buka/reload. Metadata suite: `tests/output/browser-suite-result.json`; laporan terpisah mengikuti nama suite. Tidak ada error JavaScript atau kegagalan request aset pada pengujian akhir.

Sintaks seluruh JavaScript dan AST Python lulus; YAML workflow dan dependensi deploy pada job test diperiksa; `pip check` dan `git diff --check` lulus. Tidak tersedia konfigurasi lint atau langkah build terpisah pada aplikasi statis ini. Server pengujian dihentikan oleh runner. Pemeriksaan HTTP terarah lulus: GET/HEAD, panjang konten HTTP/1.1, header lokal, dan penolakan source pengembang.

Perbaikan terverifikasi:

- Anggaran backup lengkap 100 MiB diperiksa sebelum penyimpanan/ekspor/impor. Kasus 16 lampiran maksimum ditolak sebelum transaksi database dibuka; data lama tidak berubah.
- Pemulihan JSON valid tersedia saat journal korup. Metadata revisi tetap dibaca tanpa harus menerima data korup; konflik tab lain dan batas safe integer diuji.
- Tanggal masa depan pada seluruh jenis catatan impor ditolak. MIME yang tidak sesuai signature ditolak; PNG asli bernama HTML diunduh sebagai PNG dengan byte identik.
- Konfirmasi hapus menyebut akun, firm, jenis transaksi, tanggal, dan nominal. Fokus berpindah dari detail ke input edit; traversal Tab mobile tidak tertutup navigasi tetap.
- Mode contoh menonaktifkan mutasi dan mempertahankan akses navigasi/detail. Keluar contoh mempertahankan journal pribadi secara persis.
- Daftar 300 akun/transaksi diuji sebagai enam halaman berisi 50 item, beserta filter dan tombol sebelumnya/berikutnya. Detail 122 transaksi diuji dalam tiga halaman dengan total akun tetap lengkap.
- Pengingat backup muncul lagi setelah edit; unduhan sesuai data; kontrol penyimpanan tetap menampilkan keputusan browser yang sebenarnya. Guard iframe aplikasi diuji dengan srcdoc karena server lokal sudah menolak framing melalui header.
- Agregasi total dan ringkasan akun berjalan linear. Benchmark fiktif 10.000 akun + 10.000 biaya + 10.000 payout menghasilkan median sekitar 3,2 ms untuk `Ledger.totals` pada mesin ini; ini bukan jaminan waktu render perangkat lain. Formatter angka/tanggal dicache dan DOM daftar dibatasi pagination.
- Workflow menguji aplikasi sebelum deployment dan hanya mengemas sembilan file publik. Runtime GitHub Actions dan deployment diverifikasi terpisah melalui GitHub setelah push.

Diagnostik mempersempit timeout startup yang semula belum diketahui: satu request `app.js` gagal dengan `net::ERR_SOCKET_NOT_CONNECTED`, sementara dokumen selesai dimuat dan script lain tersedia. Kegagalan direproduksi pada profil browser baru kelima. Server lokal kemudian memakai HTTP/1.1; 24 siklus buka/reload lulus pada tes terarah, diikuti 24 siklus dalam seluruh suite akhir. Batas timeout tes tidak dinaikkan. Bukti sebelum perbaikan: `tests/output/reload-diagnostic.json`; regresi permanen: `tests/startup.py`.

Tampilan representatif ringkasan mobile, transaksi mobile, serta pengaturan desktop diperiksa langsung setelah integrasi; tema monokrom dipertahankan. Batas Safari/Firefox/perangkat fisik dan origin hosting dicatat di bagian Batas verifikasi.

## Bukti rebuild sebelumnya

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

Chromium, Firefox, dan engine Playwright WebKit telah diuji otomatis. Safari asli 27.0.1 terverifikasi sebagian sesuai bagian terbaru; pemilih/upload file native dan unduhan ke disk belum terverifikasi. Screen reader nyata dan perangkat HP fisik belum diuji. Pengujian mobile memakai emulasi viewport serta sentuhan sintetis; Firefox tidak mendukung flag emulasi `is_mobile`. Pemeriksaan visual mencakup tampilan representatif; ini bukan audit aksesibilitas menyeluruh. Pengukuran overflow browser lulus.

Lampiran diperlakukan sebagai file yang diunduh, bukan dipratinjau sebagai HTML. Validasi MIME/Base64/signature/ukuran dan ekstensi unduhan aman bukan pemindai malware atau pemeriksa struktur dokumen mendalam.

GitHub Pages berbagi origin antarproyek pada hostname yang sama. Isolasi penuh memerlukan hostname/domain khusus; file statis tidak dapat mengatur header HTTP `frame-ancestors` atau `X-Content-Type-Options`. Penolakan iframe oleh aplikasi merupakan pertahanan tambahan, bukan pengganti header hosting.

Screenshot:
- `tests/output/desktop-empty.png`
- `tests/output/layout-overview-1440.png`
- `tests/output/layout-overview-390.png`
- `tests/output/layout-accounts-1440.png`
- `tests/output/layout-activity-390.png`
- `tests/output/layout-settings-1440.png`
- `tests/output/layout-form-mobile.png`

Data pada screenshot mode contoh diberi label ilustrasi dan bukan data finansial pengguna.
