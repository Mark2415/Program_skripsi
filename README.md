# Cafe Forecast DSS - Kafe X

Proyek mandiri untuk Kafe X (nama disamarkan): ambil data, ETL, EDA, analisis, dan dashboard.

## Susunan
```
Program_skripsi/
├── 1_Proses_Data.bat     ETL, EDA, analisis
├── 2_Buka_Dashboard.bat
├── notebook/             01_ETL, 02_EDA, 03_Analisis
├── skrip/                data_github.py, buat_admin.py, scrap_cuaca.py, scrap_libur.py
├── dashboard/            aplikasi Streamlit
├── database/             dibuat ETL: cafe.db
├── hasil/                dibuat saat diproses: export, eda, analisis
└── logs/                 dibuat ETL
```

## Data mentah: baca saja, tidak disimpan
ETL membaca repo privat `github.com/Mark2415/data` langsung ke memori. Tidak ada salinan data mentah di komputer dan program tidak menulis ke repo.
CSV yang Anda unggah sendiri lewat dashboard tetap diarsipkan di `%USERPROFILE%\\unggahan_kafe` (di luar folder program).
Bila menjalankan notebook manual di Jupyter, hapus output sel sebelum menyimpan atau mengunggah.

## Persiapan sekali saja
1. Pasang Python 3.10+ dan Git for Windows.
2. Salin `secret.env.contoh` menjadi `secret.env`, isi `CAFE_HMAC_SECRET` dengan kunci lama Anda.
Cara cepat untuk langkah 2 dan 3 (memakai secret lama): `python skrip/salin_secret_lama.py "C:/jalur/ke/SKRIPSI"`.
3. Akun admin: jalankan `python skrip/buat_admin.py`, tempel hasilnya ke `secret.env`, dan isi `CAFE_CONTACT_EMAIL`.
4. Opsional: untuk membawa akun dashboard lama, salin `akun_cadangan.json` lama ke `dashboard/runtime/`.

## Menjalankan
1. `1_Proses_Data.bat` (pertama kali membuat `.venv` dan memasang pustaka; login GitHub bila diminta; analisis bisa 10-60 menit).
2. `2_Buka_Dashboard.bat`, lalu buka http://localhost:8501.

Cek akses data saja: `python skrip/data_github.py`.

## Cuaca dan hari libur
Bila ETL menyatakan cuaca atau kalender belum cukup:
```
python skrip/scrap_cuaca.py --mulai 2024-09-01 --sampai-hari-ini
python skrip/scrap_libur.py --mulai 2024-09-01 --sampai-hari-ini
```
Hasilnya di `hasil/cuaca_baru/`. Unggah sendiri ke repo data, lalu jalankan ulang ETL.

## Variabel lingkungan (opsional)
`CAFE_BASE_DIR`, `CAFE_UPLOAD_DIR`, `CAFE_DATA_BRANCH`, `GITHUB_TOKEN`, `CAFE_DB_PATH`, `CAFE_DATA_REPO`, `CAFE_OUT_DIR`, `CAFE_EDA_OUT`, `CAFE_ANA_OUT`, `CAFE_RUNTIME_DIR`.

## Keamanan
Jangan unggah `secret.env`, `database/`, `hasil/`, atau `dashboard/runtime/` ke repo publik (sudah masuk `.gitignore`).
