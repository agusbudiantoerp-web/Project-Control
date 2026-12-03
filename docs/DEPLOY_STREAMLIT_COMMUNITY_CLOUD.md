# Deploy AI Project Control ke Streamlit Community Cloud (gratis)

Dokumen ini menggunakan Streamlit Community Cloud, bukan Render. Konfigurasi Docker/Render yang sebelumnya disiapkan sudah dikeluarkan dari branch deployment ini. Tidak ada service Render yang dibuat atau disetujui. Tidak diperlukan kartu pembayaran untuk deployment Community Cloud pada paket gratis yang tersedia.

## 1. Deploy dari GitHub

1. Buka https://share.streamlit.io/ dan masuk menggunakan akun GitHub yang memiliki akses ke repository.
2. Pilih **Create app**.
3. Repository: `agusbudiantoerp-web/Project-Control`.
4. Branch: `ai-project-control-integration`.
5. Main file path: `app.py`.
6. Buka **Advanced settings** sebelum deploy dan pilih **Python 3.11** agar sesuai dengan lingkungan aplikasi dan library Primavera yang digunakan.
7. Pilih **Deploy** dan tunggu proses instalasi dependensi serta startup selesai.
8. Setelah sukses, salin URL `*.streamlit.app` yang diberikan Streamlit. URL tersebut yang nantinya dipasang sebagai tombol Launch pada website portfolio.

## 2. Secrets dan akses aplikasi

Di aplikasi Streamlit Cloud, buka **App settings → Secrets** dan tambahkan konfigurasi berikut. Ganti nilai contoh dengan password/API key milik sendiri; jangan pernah commit secrets ke GitHub.

```toml
PROJECT_CONTROL_REQUIRE_AUTH = "true"
PROJECT_CONTROL_ACCESS_PASSWORD = "GANTI_DENGAN_PASSWORD_PANJANG_DAN_UNIK"

# Isi hanya jika fitur terkait digunakan:
GROQ_API_KEY = ""
GEMINI_API_KEY = ""
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""
```

Gerbang password saat ini adalah shared-password sederhana. Semua pengguna yang mengetahui password memiliki akses yang sama; belum ada akun individual atau role-based access control.

## 3. Batasan paket gratis dan data

- Aplikasi dapat tidur ketika tidak aktif dan memerlukan waktu untuk bangun kembali.
- Resource CPU/RAM dan penggunaan memiliki batas paket gratis Streamlit.
- Penyimpanan lokal SQLite pada Community Cloud **tidak dijamin persisten**. Data dapat hilang saat aplikasi direstart, diredeploy, atau instance diganti.
- Gunakan hanya data demo/non-rahasia untuk uji coba. Jangan unggah data kontrak, biaya, tender, payroll, atau dokumen proyek rahasia ke instance demo.
- Fitur backup/restore dapat membuat file backup, tetapi tidak menggantikan backup eksternal yang aman dan tahan lama.
- Jangan menganggap Community Cloud sebagai database multi-user/produksi. Untuk data operasional, diperlukan database eksternal persisten dan kontrol akses yang sesuai; hal tersebut dapat menimbulkan biaya terpisah.

## 4. Verifikasi setelah deploy

- Buka URL aplikasi dan pastikan layar login tampil.
- Masukkan shared password yang dikonfigurasi.
- Buka seluruh halaman dari sidebar.
- Uji impor menggunakan dataset dummy.
- Uji Groq/Gemini/Telegram hanya setelah secrets terkait diisi dan dengan persetujuan pengiriman data yang sesuai.
- Periksa log aplikasi jika proses build atau startup gagal.

## 5. Menghubungkan ke website portfolio

Setelah URL `*.streamlit.app` berhasil dibuat dan diuji, tambahkan URL tersebut sebagai properti `launch` pada entri AI Project Control di `projects.json` repository `ulilabsyor89`. Tombol Launch tidak boleh diarahkan ke URL tebakan atau aplikasi lain.
