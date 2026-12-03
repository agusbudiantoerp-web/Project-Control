# Streamlit Community Cloud — peta aplikasi mandiri

Repository: `agusbudiantoerp-web/Project-Control`  
Branch: `ai-project-control-integration`

Setiap proyek yang memang memiliki fungsi aplikasi tersendiri disiapkan dengan entrypoint Streamlit dan dependency masing-masing. Satu baris = satu aplikasi / satu URL Streamlit.

| No. | Aplikasi | Main file path | Dependency file | Fungsi utama |
|---:|---|---|---|---|
| 1 | AI Project Control — Primary | `app.py` | `requirements.txt` (root) | Workspace multipage terintegrasi: CPM, EVM, risiko, Monte Carlo, XER, manpower, BOQ, forecast, laporan |
| 2 | AI Project Control — Legacy V1 | `ai_project_control/app.py` | `ai_project_control/requirements.txt` | Aplikasi versi historis, database/workspace terpisah |
| 3 | EVM Performance Dashboard | `EVM_Project-main/streamlit_app.py` | `EVM_Project-main/requirements.txt` | Upload Excel MS Project, hitung PV/EV/AC/CV/SV/CPI/SPI, ekspor Excel |
| 4 | Project Controls Dashboard | `project-controls-dashboard-main/streamlit_app.py` | `project-controls-dashboard-main/requirements.txt` | Upload 4 CSV: time-phased EVM, milestone, risk, change; forecast, ringkasan, ekspor XLSX |
| 5 | PM Controls Workbench | `pmcontrols-main/streamlit_app.py` | `pmcontrols-main/requirements.txt` | CPM, PERT + Monte Carlo, schedule crashing (LP), EVM dari PMB JSON |

## Cara membuat setiap aplikasi

1. Login ke https://share.streamlit.io/ menggunakan akun GitHub yang memiliki akses ke repository.
2. Pilih **Create app** → **Deploy a public app from GitHub** (label dapat sedikit berbeda).
3. Repository: `agusbudiantoerp-web/Project-Control`.
4. Branch: `ai-project-control-integration`.
5. Masukkan `Main file path` persis seperti tabel.
6. Deploy. Ulangi langkah tersebut untuk setiap aplikasi yang ingin memiliki URL sendiri.

Masing-masing aplikasi di atas mempunyai entrypoint tersendiri. Jangan mengubah semua Main file path ke `app.py`, karena itu akan membuka aplikasi utama yang sama, bukan aplikasi di folder masing-masing.

## Folder lain dalam repository

| Folder | Keputusan |
|---|---|
| `tppsci-project-controls-suite-master` | Aplikasi web Vite/TypeScript yang berdiri sendiri. Pertahankan sebagai web app; bukan Streamlit. |
| `Manajemen Proyek/` | Saat audit branch ini, belum ada file aplikasi di dalam folder. Belum ada dasar untuk membuat aplikasi terpisah. |
| `pages/` | Halaman multipage milik aplikasi utama `app.py`, bukan aplikasi mandiri. |
| `docs/`, `tests/`, `.github/` | Dokumentasi, pengujian, dan workflow; bukan aplikasi end-user. |
| `ai_project_control/` selain `app.py` | Modul engine yang dipakai aplikasi V1; bukan masing-masing aplikasi UI mandiri. |

## Batas fungsi / catatan penggunaan

- **EVM Performance Dashboard:** membutuhkan kolom Baseline Cost, Actual Cost, dan % Complete. Jika penyebut CPI/SPI nol, rasio ditampilkan N/A, bukan diasumsikan 1.
- **Project Controls Dashboard:** empat CSV dapat diunggah langsung. Jika tidak mengunggah, aplikasi memakai file contoh dalam folder `data/`. BAC dan tanggal baseline wajib disesuaikan melalui sidebar.
- **PM Controls Workbench:** CPM/PERT menerima CSV atau tabel aktivitas; crashing memerlukan `duration`, `crash_duration`, dan `crash_cost`; EVM memerlukan PMB JSON yang dibuat dengan `pm.plan(...).save(...)`.
- **AI Project Control — Primary:** memakai SQLite lokal. Filesystem Streamlit Cloud tidak boleh dianggap penyimpanan permanen/multi-user. Jangan gunakan data operasional penting sebelum database persisten bersama, autentikasi, otorisasi dan backup disiapkan.
- **AI Project Control — Legacy V1:** workspace/database terpisah; data tidak tersinkron dengan aplikasi utama.
- Fitur Groq/Gemini dan Telegram memerlukan secrets di pengaturan aplikasi Streamlit. Jangan simpan API key atau token di GitHub.

## Status validasi

Workflow GitHub Actions ditambahkan untuk memeriksa sintaks entrypoint mandiri dan smoke-test engine PM Controls. Pengujian engine pada GitHub tidak otomatis membuat aplikasi pada akun Streamlit, mengatur secrets, atau menggantikan uji browser pada setiap URL. Setiap aplikasi baru boleh disebut live setelah URL aktif dan smoke test melalui browser berhasil.
