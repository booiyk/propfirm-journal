# Propfolio — journal pembelian akun prop firm

Aplikasi pribadi untuk mencatat pembelian akun/challenge, biaya tambahan, payout, dan ROI. Seluruh nominal menggunakan USD ($), dengan dua angka desimal. Tidak ada jurnal trade atau koneksi ke platform trading.

## Buka aplikasi

Alamat tetap: http://127.0.0.1:8787

Di Mac, klik dua kali `Buka Propfolio.command`. Biarkan jendela Terminal terbuka selama menggunakan aplikasi. Jika server sudah berjalan, langsung buka alamat di atas; jangan mengganti port.

Alternatif dari Terminal:

    cd /Users/adrian/propfirm-journal
    python3 serve.py --open

Tekan Ctrl+C di Terminal server untuk menghentikannya. Aplikasi tidak memerlukan API berbayar, akun, atau instalasi paket tambahan untuk penggunaan normal. Python 3 diperlukan untuk server lokal. Aset, ikon, dan kode UI dibuat di proyek ini; font memakai font sistem perangkat tanpa Google Fonts/CDN.

Gunakan alamat, port, perangkat, profil, dan browser yang sama. `localhost` dan `127.0.0.1` merupakan tempat penyimpanan browser yang berbeda. Jangan membuka `index.html` langsung sebagai file, karena origin penyimpanannya berbeda dan dukungan IndexedDB file lokal tidak konsisten.

## Mulai mencatat

1. Klik Tambah akun. Isi firm, nama paket/akun, besaran akun, harga setelah diskon, tanggal pembelian, dan status. Nomor pesanan, catatan, serta bukti pembelian opsional.
2. Besaran akun adalah nilai akun challenge, misalnya $10,000. Harga pembelian adalah uang yang benar-benar dibayar. Keduanya dipisahkan dan ROI hanya menggunakan biaya yang dibayar.
3. Buka Akun prop firm untuk menambah biaya reset, aktivasi, atau biaya lain lewat tombol + Biaya.
4. Klik Catat payout atau + Payout pada akun. Isi nominal bersih setelah profit split/potongan. Pilih Sudah diterima hanya saat uang sudah masuk.
5. Payout yang baru diajukan diberi status Masih menunggu. Saat uang diterima, edit payout itu, ubah status, dan perbarui tanggal diterima. Jangan membuat duplikat untuk payout yang sama.
6. Buka Detail akun untuk melihat transaksi terkait, mengedit akun, dan mengubah status. Status Gagal atau Ditutup mempertahankan biaya dalam total. Menghapus akun juga menghapus semua biaya dan payout terkait, setelah konfirmasi.
7. Transaksi menyediakan filter akun, jenis, dan rentang tanggal, serta aksi edit/hapus dan unduh bukti. Analisis menyediakan grafik 6/12 bulan, bulan akhir historis, dan tabel bulanan.

## Perhitungan

- Total biaya = harga pembelian + seluruh biaya tambahan akun.
- Total payout = hanya payout berstatus diterima.
- Hasil bersih = total payout diterima − total biaya.
- ROI = hasil bersih ÷ total biaya × 100%.
- Sisa balik modal = maksimum(total biaya − payout diterima, 0).
- ROI seluruh akun menggunakan jumlah biaya dan payout seluruh akun, bukan rata-rata ROI masing-masing.
- Akun gagal/ditutup tetap dihitung. Payout menunggu tidak masuk hasil bersih atau ROI.
- Biaya nol menghasilkan ROI “—”, karena persentasenya tidak terdefinisi.
- Besaran akun challenge tidak masuk modal ROI.
- Ringkasan total mencakup seluruh masa pencatatan. Pilihan bulan hanya membatasi grafik/tabel bulanan.
- Analisis biaya per firm mencakup semua akun dan diberi label tersendiri. Filter akun membatasi metrik dan grafik.
- Nominal disimpan sebagai bilangan bulat sen untuk menghindari pembulatan desimal biner pada pencatatan uang.

## Penyimpanan dan backup

Data disimpan di IndexedDB browser pada alamat situs ini, bukan di file proyek atau server Python. Lampiran juga tersimpan lokal. Menghapus data situs/browser, mode privat, profil lain, ganti perangkat, atau ganti alamat dapat membuat data tidak tersedia. Aplikasi tidak melakukan sinkronisasi cloud.

Pengaturan & backup → Unduh JSON menyertakan akun, biaya, payout, dan bukti pembayaran. Simpan file hasil unduhan di folder yang aman; aplikasi hanya mengetahui unduhan dimulai, tidak dapat memastikan file akhirnya disimpan oleh browser.

Pulihkan dari backup mengganti seluruh journal, setelah file divalidasi dan pengguna mengonfirmasi. Unduh backup journal saat ini sebelum menggantinya. Impor bukan penggabungan.

Bukti didukung: PNG, JPEG, WebP, PDF; maksimal 5 MB per file. Backup yang diimpor maksimal 100 MB. Jika file backup tumbuh melewati batas itu, kurangi lampiran besar sebelum ekspor. Ruang total mengikuti kapasitas dan kebijakan browser; kegagalan tulis ditampilkan dan data tidak dianggap tersimpan.

Mode contoh hanya pratinjau dengan firm dan transaksi fiktif. Contoh tidak ditulis ke journal. Keluar mode contoh atau reload untuk kembali ke data pribadi. Edit dinonaktifkan di mode contoh.

Perubahan bersamaan dari tab lain dilindungi nomor revisi. Jika muncul pesan konflik, tutup formulir dan reload sebelum mengedit ulang.

## Privasi

Pada mode lokal, server hanya mendengarkan `127.0.0.1`, sehingga dashboard tidak dibagikan ke jaringan. Tidak ada telemetri, font online, koneksi API trading, atau pengiriman data journal ke layanan eksternal. File backup berisi data dan bukti pembayaran tanpa enkripsi; perlakukan sebagai dokumen pribadi.

## GitHub Pages

Aplikasi dapat disajikan sebagai situs statis dari root branch `main`, tanpa langkah build. File `.nojekyll` mempertahankan penyajian aset apa adanya. GitHub Pages mengirimkan file antarmuka ke browser; akun, transaksi, dan lampiran journal tetap disimpan di IndexedDB browser.

Alamat Pages dan `127.0.0.1` mempunyai penyimpanan terpisah. Untuk memindahkan journal, unduh backup dari alamat lama lalu pulihkan di alamat baru. Pemulihan mengganti journal tujuan setelah konfirmasi. Tidak ada sinkronisasi otomatis antaralamat atau perangkat.

## Pengujian pengembang

Dari folder proyek, siapkan dependency tes dalam virtual environment (terverifikasi dengan Python 3.13):

    python3.13 -m venv .venv
    .venv/bin/python -m pip --cache-dir .cache/pip install -r requirements-dev.txt
    export PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright"
    .venv/bin/python -m playwright install chromium

Jalankan server di terminal terpisah:

    .venv/bin/python serve.py

Di terminal pengujian, gunakan folder proyek yang sama:

    export PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright"
    node --test tests/core.test.cjs
    .venv/bin/python tests/e2e.py
    .venv/bin/python tests/edge.py
    .venv/bin/python tests/layout.py

Tes browser memakai Python Playwright dengan Chromium serta konteks browser terisolasi. Fixture merupakan data fiktif dan tidak mengubah browser harian pengguna. Screenshot dan laporan tes tersimpan di `tests/output/`. Virtual environment, cache browser, dan hasil pengujian dikecualikan dari Git. Hentikan server dengan Ctrl+C setelah pengujian. Lihat `QA.md` untuk hasil dan batas pengujian.
