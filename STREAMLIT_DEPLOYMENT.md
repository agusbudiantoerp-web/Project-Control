# Streamlit Community Cloud — peta aplikasi mandiri

Repository: `agusbudiantoerp-web/Project-Control`  
Branch: `ai-project-control-integration`

Aplikasi berikut dipasang sebagai **aplikasi Streamlit terpisah**, masing-masing memiliki URL, entrypoint, dan dependency file sendiri. Pilih satu baris per proses deployment.

| No. | Aplikasi | Main file path | Dependency file | Karakter aplikasi |
|---:|---|---|---|---|
| 1 | AI Project Control — Primary | `app.py` | `requirements.txt` (root) | Workspace utama multipage |
| 2 | AI Project Control — Legacy V1 | `ai_project_control/app.py` | `ai_project_control/requirements.txt` | Aplikasi V1 historis yang berdiri sendiri |
| 3 | EVM Performance Dashboard | `EVM_Project-main/streamlit_app.py` | `EVM_Project-main/requirements.txt` | Analisis EVM dari Excel Microsoft Project |
| 4 | Project Controls Dashboard | `project-controls-dashboard-main/streamlit_app.py` | `project-controls-dashboard-main/requirements.txt` | Status proyek, tren EVM, milestone, risiko, dan perubahan |
| 5 | PM Controls Workbench | `pmcontrols-main/streamlit_app.py` | `pmcontrols-main/requirements.txt` | CPM, PERT/Monte Carlo, crashing, dan EVM |

## Cara membuat setiap aplikasi

1. Login ke https://share.streamlit.io/ menggunakan akun GitHub yang memiliki akses ke repository.
2. Pilih **Create app** → **Deploy a public app from GitHub** (label dapat sedikit berbeda).
3. Repository: `agusbudiantoerp-web/Project-Control`.
4. Branch: `ai-project-control-integration`.
5. Masukkan `Main file path` persis seperti tabel di atas.
6. Deploy. Ulangi proses tersebut untuk setiap aplikasi yang ingin dipasang.

Streamlit Community Cloud biasanya mendeteksi `requirements.txt` di root atau di direktori entrypoint. Pastikan dependency file yang sesuai berada di direktori aplikasi; bila Cloud memilih file yang berbeda, deployment log akan memperlihatkan dependency yang dipasang.

## Folder yang tidak dipaksakan menjadi Streamlit

| Folder | Keputusan | Alasan |
|---|---|---|
| `tppsci-project-controls-suite-master` | Aplikasi mandiri, tetapi bukan Streamlit | Aplikasi web Vite/TypeScript; pertahankan UI browser aslinya dan deploy sebagai static web app. |
| `tests/` dan folder test di setiap proyek | Bukan aplikasi | Berisi pengujian otomatis. |
| Modul/library di dalam `ai_project_control/` | Tidak dipisah satu per satu | Komponen engine yang digunakan oleh aplikasi V1/utama, bukan produk UI mandiri. |

## Batas fungsi yang perlu diketahui

- **EVM Performance Dashboard:** menerima workbook Excel dan menghasilkan workbook EVM. CPI/SPI ditampilkan N/A bila penyebut nol; hasil bergantung pada kolom Baseline Cost, Actual Cost, dan % Complete.
- **Project Controls Dashboard:** entrypoint Streamlit yang tersedia saat ini menjalankan dataset demonstrasi bawaan. Upload empat dataset proyek belum tersedia pada UI ini; jangan menganggapnya siap untuk data proyek aktual sebelum fitur input tersebut dilengkapi.
- **PM Controls Workbench:** mendukung data aktivitas untuk CPM dan PERT; EVM membutuhkan PMB JSON. Kemampuan crashing dan visualisasi lanjutan engine belum seluruhnya terekspos pada UI saat ini.
- **AI Project Control — Primary:** menggunakan SQLite lokal. Filesystem Streamlit Cloud tidak boleh dianggap sebagai penyimpanan permanen atau multi-user. Jangan gunakan data rahasia/operasional penting sebelum database bersama yang persisten, autentikasi, otorisasi dan backup disiapkan.
- **AI Project Control — Legacy V1:** aplikasi lama memakai database dan workspace terpisah; data tidak tersinkron dengan aplikasi utama.
- Fitur Groq/Gemini dan Telegram memerlukan secret yang dikonfigurasi di pengaturan aplikasi Streamlit. Jangan menyimpan API key atau token di GitHub.

## Status validasi

GitHub Actions sebelumnya telah menjalankan pengujian engine untuk folder terkait. Tes CI tidak otomatis membuat aplikasi di akun Streamlit, tidak mengatur secrets, dan tidak menggantikan uji browser pada setiap URL. Setelah deployment, lakukan smoke test tiap aplikasi menggunakan data sintetis/non-rahasia. Status deployment hanya boleh disebut selesai setelah URL aplikasi benar-benar aktif dan diuji.
