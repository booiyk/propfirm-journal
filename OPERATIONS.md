# Operasional Propfolio

## CI dan perlindungan main

Workflow menguji pull request, push ke main, dan dispatch. Tiga job `Browser regression (chromium)`, `(firefox)`, dan `(webkit)` harus sukses; job agregat bernama `Required browser checks` adalah context stabil untuk branch protection. Packaging dan deploy hanya berjalan dari main setelah agregat sukses. PR tidak dapat menjalankan job deployment atau memperoleh izin Pages/OIDC dari job test.

Konfigurasi target perlindungan main: wajib pull request dan required check `Required browser checks`, branch harus mutakhir sebelum merge, force push dan penghapusan branch ditolak. Tidak diperlukan reviewer kedua untuk repo pribadi; jumlah persetujuan dapat dinaikkan ketika ada kolaborator. Setelah perlindungan aktif, perubahan berikutnya dikirim melalui branch dan PR, lalu merge setelah check lulus. Status aktivasi aktual diverifikasi melalui GitHub API, bukan disimpulkan dari file workflow.

Output diagnostik disimpan tujuh hari melalui artefak `browser-diagnostics-<engine>`. Isinya dibatasi `tests/output/` yang dihasilkan fixture fiktif; jangan menaruh data pengguna nyata atau kredensial di folder ini. Setiap suite menghasilkan log, runner menghasilkan exit code/status/durasi, dan suite visual menghasilkan screenshot. Tes gagal menghentikan packaging/deployment, tetapi artefak diagnostik tetap diunggah.

## Pengujian tiga engine

Dependency Python tetap mengikuti `requirements-dev.txt`; tidak perlu dependency runtime aplikasi tambahan. Browser Playwright ditempatkan pada `.cache/ms-playwright`, bukan pemasangan global.

    export PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ms-playwright"
    .venv/bin/python -m playwright install chromium firefox webkit
    node --test tests/core.test.cjs
    .venv/bin/python tests/run_browser.py
    JOURNAL_BROWSER=firefox .venv/bin/python tests/run_browser.py
    JOURNAL_BROWSER=webkit .venv/bin/python tests/run_browser.py

Runner menggunakan localhost dan menghentikan server/proses tes yang dimulainya sendiri; port yang sudah dipakai membuat runner berhenti tanpa menyentuh proses lama. Ketiga perintah browser dijalankan berurutan. `tests/sync.py` juga memakai server port acak miliknya sendiri untuk kasus dua tab. WebKit menguji engine, bukan aplikasi Safari asli. Simulasi sentuhan menguji handler touch dan layout, bukan ergonomi perangkat fisik.

## Origin khusus

Status: nama domain milik pemilik belum diberikan; belum ada CNAME, perubahan DNS, pembelian domain, atau perpindahan hosting.

Untuk memisahkan penyimpanan dari proyek lain pada hostname Pages, gunakan hostname khusus yang hanya menyajikan Propfolio. Setelah pemilik memberikan domain yang dikuasainya, langkah aktivasi adalah verifikasi kepemilikan domain, pemeriksaan DNS yang sesuai jenis domain, pemasangan custom domain pada Pages, lalu verifikasi HTTPS sebelum alamat lama dialihkan. Jangan menambahkan CNAME berisi placeholder ke artefak aktif. Deployment saat ini tetap menggunakan alamat Pages yang sudah bekerja.

Jika kontrol header HTTP penuh dibutuhkan, hosting/proxy pada origin tersebut harus mendukung `Content-Security-Policy` dengan `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, dan kebijakan TLS yang sesuai. Server lokal sudah mengirim header perlindungannya; meta CSP dan guard iframe aplikasi bukan pengganti seluruh header hosting.

Perpindahan origin memindahkan tempat IndexedDB: unduh backup normal dari alamat lama, buka alamat baru, pulihkan setelah konfirmasi, lalu cocokkan jumlah akun/transaksi dan lampiran. Tidak ada sinkronisasi otomatis dan database asli tidak dihapus oleh prosedur ini. Salinan pemulihan mentah harus diperbaiki sebelum menjadi backup normal yang dapat diimpor.

## Pemeriksaan manual yang belum dapat digantikan otomatis

Status berikut sengaja tidak dianggap lulus hanya karena CI hijau:

| Pemeriksaan | Langkah dan hasil yang diharapkan | Status |
| --- | --- | --- |
| Safari asli | Tambah/edit akun dan payout, reload, ekspor/impor fixture, navigasi, serta fokus dialog | Diverifikasi sebagian pada Safari 27.0.1: 11 fungsi dalam dua tahap terisolasi; pemilih/upload file dan penyimpanan unduhan ke disk masih perlu uji manual |
| Screen reader | VoiceOver/NVDA: telusuri landmark, heading, label form, error, status simpan, navigasi halaman, dan konfirmasi hapus; pengumuman harus bermakna dan fokus tidak hilang | Belum dijalankan dengan pembaca layar nyata |
| HP fisik | iOS/Android: input uang/tanggal, pemilihan lampiran, keyboard virtual, scroll dialog, unduh backup, rotasi layar, dan tap navigasi | Belum dijalankan pada perangkat fisik |

Tes otomatis memeriksa ARIA snapshot, label kontrol/ID unik, skip link, fokus dialog, keyboard mobile, dan sentuhan sintetis. Tidak ada klaim sertifikasi aksesibilitas menyeluruh.

Pada pengujian Safari asli, SafariDriver berhasil memilih file tetapi pembacaan `FileReader` pada kontrol terpisah gagal `NotReadableError`, baik dari path proyek maupun folder sementara. Byte yang sama dapat dibaca melalui `File`/`DataTransfer` API. Penyebab belum dapat dipastikan sebagai bug aplikasi; hasil ini tidak membuktikan pemilih file manual bermasalah. Impor/lampiran pada tes fungsi memakai File API. Isi Blob/JSON, byte lampiran, MIME, dan nama unduhan diperiksa; klik unduhan OS ditahan sehingga penyimpanan ke disk belum diverifikasi. Bukti lokal: `tests/output/safari-native-summary.json` dan laporan sumber di dalamnya; hasil tersebut tidak masuk Git.

Untuk menuntaskan pemeriksaan manual Safari, gunakan origin/profil khusus pengujian yang journal-nya dipastikan kosong dan fixture fiktif, lalu:

1. Tambahkan akun dengan PNG/PDF melalui pemilih file Safari, simpan, dan reload; akun serta lampiran harus tetap tersedia tanpa pesan gagal baca.
2. Unduh bukti dan backup JSON; periksa file benar-benar tersimpan, bukti dapat dibuka, serta isi backup sesuai fixture.
3. Edit nama akun, pilih backup tadi lewat pemilih file, batalkan pemulihan, lalu ulangi dan konfirmasi; batal harus mempertahankan edit, sedangkan konfirmasi harus mengembalikan fixture beserta lampirannya.

Jangan menjalankan pemulihan ini pada journal pribadi: konfirmasi impor mengganti seluruh journal tujuan. Pengujian Safari otomatis memakai sesi terisolasi dan sudah menutup browser, driver, serta server miliknya sendiri.

## Lisensi

Status: belum dipilih oleh pemilik. Jangan menganggap publiknya repository sebagai keputusan lisensi. Pilihan yang diminta dalam sesi adalah MIT atau Apache-2.0; pemilik juga dapat menunda pilihan. Teks resmi baru dimasukkan sebagai LICENSE setelah pilihan jelas, beserta atribusi pemegang hak cipta yang sesuai.
