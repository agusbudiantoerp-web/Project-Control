# Deploy aplikasi Project Control ke Streamlit Community Cloud

Branch deployment: `ai-project-control-integration`  
Repository: `agusbudiantoerp-web/Project-Control`

Repository ini menyiapkan lima aplikasi Streamlit independen. Setiap aplikasi dibuat sebagai deployment tersendiri, dengan URL, entrypoint, dan dependency file masing-masing. Tidak perlu membuat repository GitHub baru.

## 1. Daftar aplikasi dan Main file path

| No. | Nama aplikasi | Main file path | Dependency |
|---:|---|---|---|
| 1 | AI Project Control — Primary | `app.py` | `requirements.txt` di root |
| 2 | AI Project Control — Legacy V1 | `ai_project_control/app.py` | `ai_project_control/requirements.txt` |
| 3 | EVM Performance Dashboard | `EVM_Project-main/streamlit_app.py` | `EVM_Project-main/requirements.txt` |
| 4 | Project Controls Dashboard | `project-controls-dashboard-main/streamlit_app.py` | `project-controls-dashboard-main/requirements.txt` |
| 5 | PM Controls Workbench | `pmcontrols-main/streamlit_app.py` | `pmcontrols-main/requirements.txt` |

**Penting:** setiap deployment harus memakai Main file path yang berbeda sesuai tabel. Jika semuanya memakai `app.py`, semua URL akan membuka aplikasi utama yang sama.

## 2. Membuat lima deployment

Untuk setiap aplikasi, ulangi proses berikut:

1. Buka https://share.streamlit.io/ dan login dengan akun GitHub yang memiliki akses ke repository.
2. Pilih **Create app**.
3. Pilih **Deploy a public app from GitHub** (nama menu dapat berubah).
4. Repository: `agusbudiantoerp-web/Project-Control`.
5. Branch: `ai-project-control-integration`.
6. Masukkan satu `Main file path` dari tabel di atas.
7. Buka **Advanced settings** dan pilih Python **3.11**.
8. Pilih **Deploy**.
9. Setelah aplikasi aktif, simpan URL `*.streamlit.app` yang diberikan.
10. Ulangi dari langkah 2 untuk aplikasi berikutnya, menggunakan Main file path yang berbeda.

Nama aplikasi dapat dibedakan, misalnya `ai-project-control`, `ai-project-control-v1`, `evm-performance-dashboard`, `project-controls-dashboard`, dan `pm-controls-workbench`.

## 3. Secrets untuk aplikasi utama

Hanya konfigurasi fitur yang benar-benar dipakai yang perlu dimasukkan. Buka **App settings → Secrets** pada deployment AI Project Control Primary. Contoh:

```toml
PROJECT_CONTROL_REQUIRE_AUTH = "true"
PROJECT_CONTROL_ACCESS_PASSWORD = "GANTI_DENGAN_PASSWORD_PANJANG_DAN_UNIK"

# Opsional — isi jika mengaktifkan fitur AI atau Telegram
GROQ_API_KEY = ""
GEMINI_API_KEY = ""
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""
```

Jangan commit API key, password, token Telegram, atau file `secrets.toml` ke GitHub. Untuk aplikasi EVM, Project Controls, dan PM Controls, tidak diperlukan API key untuk fungsi analisis inti.

Shared-password adalah gerbang akses sederhana, bukan akun individual atau role-based access control. Jangan bagikan password kepada pihak yang tidak berwenang.

## 4. Batasan penyimpanan dan data

- Community Cloud dapat membuat aplikasi tidur ketika tidak aktif dan memerlukan waktu untuk bangun kembali.
- Penyimpanan file lokal/SQLite tidak boleh dianggap persisten. Data lokal dapat hilang saat restart, redeploy, atau instance diganti.
- Untuk uji coba gunakan data sintetis/non-rahasia. Jangan unggah tender, kontrak, payroll, data biaya rahasia, atau dokumen klien.
- Aplikasi Primary dan Legacy V1 memiliki workspace/database terpisah. Data keduanya tidak tersinkron.
- EVM Performance Dashboard membutuhkan kolom Baseline Cost, Actual Cost, dan % Complete.
- Project Controls Dashboard menerima empat CSV: cost/schedule timeseries, milestone, risk, dan change register.
- PM Controls Workbench menerima data aktivitas untuk CPM/PERT/crashing; fitur EVM memerlukan PMB JSON yang dibuat dengan `pm.plan(...).save(...)`.

## 5. Uji penerimaan setelah setiap deployment

Untuk setiap URL:

1. Pastikan aplikasi terbuka tanpa error.
2. Uji dataset contoh yang tersedia.
3. Uji upload file dummy yang formatnya benar.
4. Periksa KPI dan hasil perhitungan terhadap hasil yang diketahui.
5. Uji tombol unduh Excel/CSV/JSON yang tersedia.
6. Periksa **Manage app → Logs** jika build atau startup gagal.

GitHub Actions memeriksa sintaks entrypoint dan menjalankan smoke test engine/data pipeline. CI hijau tidak berarti aplikasi sudah dibuat di akun Streamlit atau telah lolos pengujian browser.

## 6. Aplikasi web TPPSCI

Folder `tppsci-project-controls-suite-master` adalah aplikasi web Vite/TypeScript, bukan aplikasi Streamlit. Pertahankan sebagai web app terpisah (misalnya GitHub Pages atau static hosting) agar antarmuka aslinya tidak hilang.

## 7. Integrasi ke website portfolio

Setelah setiap URL benar-benar aktif dan diuji, URL dapat ditambahkan sebagai tombol Launch pada website portfolio. Jangan menggunakan URL tebakan. Simpan URL aktual dan cocokkan dengan nama aplikasi yang benar.
