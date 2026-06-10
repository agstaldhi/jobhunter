# JobHunter CLI — Autonomous Job Search & Document Generator

JobHunter CLI adalah aplikasi berbasis *command-line interface* (CLI) untuk mengotomatisasi pencarian lowongan kerja, memfilter secara cerdas kesesuaian profil, mencatatnya ke Google Sheets, dan menghasilkan dokumen lamaran (Surat Lamaran & CV) menggunakan Local LLM via Ollama.

---

## 🚀 Fitur Utama
1. **Multi-Source Scraping**: Pengambilan data asinkron dari berbagai platform lowongan kerja seperti Remote OK, We Work Remotely, Kalibrr, dan Glints.
2. **Filtering Cerdas**: Menyaring lowongan kerja secara berlapis (deduplikasi, tipe kerja, pendidikan minimum, dan filter kata kunci inklusi/eksklusi).
3. **LLM Job Matching Scorer**: Menilai relevansi deskripsi pekerjaan (Job Description) dengan CV Anda menggunakan model lokal `qwen2.5:3b` via Ollama.
4. **Google Sheets Database**: Penyimpanan otomatis data pekerjaan secara terpusat untuk kemudahan pelacakan status lamaran.
5. **Document Generation**: Mengotomatisasi penulisan Cover Letter (Bahasa Indonesia/Inggris) dan pembuatan Tailored CV berformat Microsoft Word (`.docx`) menggunakan model berkualitas `qwen2.5:7b` via Ollama.

---

## 🛠️ Prasyarat & Persiapan
Sebelum menjalankan aplikasi, pastikan Anda telah menyiapkan komponen berikut:

### 1. Python 3.11+
Pastikan Python telah terpasang di Windows Anda dan sudah ditambahkan ke sistem PATH.

### 2. Google Sheets API
Aplikasi memerlukan akses untuk membaca & menulis spreadsheet:
1. Hubungkan Google Spreadsheet Anda dengan akun service account yang tertera di file `config/google-credentials.json` (email: `jobhunter-bot@jobhunter-498907.iam.gserviceaccount.com`) sebagai **Editor**.
2. Salin ID Google Spreadsheet Anda dari URL dan masukkan ke dalam file `config/config.yaml` pada bagian `google_sheets.spreadsheet_id`.

### 3. Ollama & Local LLM
Pastikan aplikasi [Ollama](https://ollama.com) telah terpasang dan berjalan di port default `11434`. Anda perlu mengunduh model berikut:
```bash
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
```

---

## ⚙️ Cara Instalasi
Jalankan file instalasi otomatis di Windows Command Prompt (CMD) Anda:
```bash
setup.bat
```
Script ini akan:
- Memasang semua pustaka Python yang diperlukan dari `requirements.txt`.
- Memasang engine browser Playwright Chromium (untuk Glints scraper).
- Melakukan pemeriksaan Ollama dan mendownload model yang dibutuhkan.
- Membuat struktur direktori output yang diperlukan.

---

## 🖥️ Panduan Penggunaan CLI

Semua instruksi dijalankan melalui terminal dengan sintaks `python main.py <command>`:

### 1. Uji Koneksi Integrasi
Gunakan perintah ini untuk memastikan koneksi ke Ollama dan Google Sheets sudah siap:
```bash
python main.py test
```

### 2. Berburu Lowongan Kerja (Hunt)
Jalankan pencarian secara berkala (looping) di semua scraper aktif:
```bash
python main.py hunt
```
Aplikasi akan otomatis mencari, menyaring, melakukan scoring AI, dan menulis data baru ke Google Sheets secara **real-time per pekerjaan**. Secara default, aplikasi akan mengulang pencarian setiap **5 menit (300 detik)**. Untuk menghentikan pencarian, cukup tekan **`Ctrl+C`** di terminal.

*Mengubah jeda waktu antar pencarian (misalnya tiap 10 menit / 600 detik):*
```bash
python main.py hunt --interval 600
```

*Mencari hanya di platform tertentu:*
```bash
python main.py hunt --source remote_ok --source kalibrr
```

### 3. Pembuatan Dokumen Lamaran (Generate)
Anda dapat membuat Cover Letter dan Tailored CV dalam format PDF/Word dengan dua mode:

* **Mode Batch (Massal - Sangat Direkomendasikan)**:
  Tinjau hasil lowongan di Google Sheets Anda terlebih dahulu. Pilih dropdown **`PASS`** pada kolom **`Keterangan`** di baris lowongan kerja yang ingin Anda lamar. Setelah itu, jalankan perintah berikut tanpa menentukan ID:
  ```bash
  python main.py generate --type all
  ```
  * **Pencegahan Duplikasi**: Aplikasi akan secara otomatis memeriksa kolom `Surat Lamaran` dan `CV Tailored` di Google Sheets. Jika dokumen sudah pernah dibuat sebelumnya, aplikasi akan **melewati (skip)** baris tersebut agar menghemat waktu dan kuota pengolahan LLM lokal Anda.
  * **Kompilasi Ulang (Force)**: Jika Anda ingin meregenerasi ulang dokumen (misalnya setelah memperbarui CV master), tambahkan flag `--force` atau `-f`:
    ```bash
    python main.py generate --type all --force
    ```
  Aplikasi akan otomatis memproses baris berstatus `pass`, mencatat nama file-nya kembali ke Sheets, dan membiarkan kolom keterangan tetap `pass` agar tidak mengganggu pelacakan Anda.

* **Mode Single (Per ID)**:
  Membuat dokumen untuk satu lowongan spesifik berdasarkan `Job ID`:
  ```bash
  python main.py generate --job-id JH-20260609-0001 --type all
  ```

*Pilihan jenis dokumen (`--type` / `-t`):*
- `cover-letter` (hanya surat lamaran)
- `cv` (hanya CV yang disesuaikan)
- `all` (keduanya sekaligus — default)

### 4. Melihat Daftar Lowongan Terbaru
Melihat daftar lowongan yang telah tersimpan di Google Sheets secara langsung melalui terminal Anda:
```bash
python main.py list --limit 15
```
*Dengan filter status loker:*
```bash
python main.py list --status baru --min-score 0.7
```

### 5. Memperbarui Status Lamaran
Perbarui status lamaran kerja Anda di Google Sheets:
```bash
python main.py update --job-id JH-20260609-0001 --status dilamar --notes "Sudah mengirim email"
```
*Pilihan status:* `baru`, `dilamar`, `ditolak`, `proses`, `disimpan`.

### 6. Menampilkan Statistik Pencarian Kerja
Melihat statistik ringkasan dari seluruh lowongan kerja yang telah dikumpulkan dan lamaran Anda:
```bash
python main.py stats
```

---

## 📂 Struktur Folder Proyek
- `config/`: Berkas konfigurasi utama (`config.yaml`), berkas credentials Sheets (`google-credentials.json`), dan master CV (`cv_s1.md`, `cv_sma.md`).
- `templates/`: Template Markdown untuk referensi Cover Letter dan tata letak CV.
- `src/`: Source code program terbagi atas module `scrapers`, `processors`, `generators`, `integrations`, dan `utils`.
- `output/`: Folder penyimpanan otomatis untuk Cover Letter dan CV hasil generasi LLM.
- `data/`: Cache deduplikasi lokal (`seen_jobs.json`).
- `logs/`: Catatan aktivitas program (`jobhunter.log`).
