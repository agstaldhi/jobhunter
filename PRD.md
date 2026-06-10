# Product Requirements Document (PRD)
## JobHunter CLI — Autonomous Job Search & Document Generator

**Versi:** 1.0.0  
**Tanggal:** 2026-06-09  
**Penulis:** Claude (Anthropic) untuk pengguna  
**Status:** Draft

---

## 1. Overview

JobHunter CLI adalah sebuah tool berbasis command-line yang berjalan secara lokal di Windows 11, dirancang untuk mengotomatisasi pencarian lowongan kerja dari berbagai sumber internet (job platform, career page perusahaan, dan teknik OSINT), mencatatnya ke Google Spreadsheet, dan menghasilkan dokumen lamaran (surat lamaran & CV yang disesuaikan) menggunakan Local LLM via Ollama — semua tanpa antarmuka grafis (UI).

---

## 2. Problem Statement

Pencarian kerja secara manual memakan waktu sangat banyak:
- Harus membuka puluhan platform secara bergantian
- Banyak lowongan "tersembunyi" yang tidak muncul di platform utama
- Surat lamaran generik mengurangi peluang diterima
- Tidak ada sistem pencatatan terpusat yang terstruktur
- CV yang tidak disesuaikan dengan posisi = kesempatan terbuang

JobHunter CLI memecahkan semua masalah ini sekaligus dalam satu perintah.

---

## 3. Goals

| # | Goal | Prioritas |
|---|------|-----------|
| G1 | Scraping otomatis dari 15+ sumber lowongan | P0 (Must Have) |
| G2 | Pencatatan terstruktur ke Google Sheets | P0 (Must Have) |
| G3 | Generate surat lamaran per posisi/perusahaan via Local LLM | P0 (Must Have) |
| G4 | Sistem konfigurasi fleksibel (posisi, pendidikan, keyword) | P0 (Must Have) |
| G5 | Tailoring CV per posisi via Local LLM | P1 (Should Have) |
| G6 | Filter lowongan berdasarkan kecocokan dengan profil | P1 (Should Have) |
| G7 | OSINT techniques untuk lowongan tersembunyi | P1 (Should Have) |
| G8 | Deduplication (tidak ada lowongan yang dicatat dua kali) | P0 (Must Have) |
| G9 | Support Indonesia (onsite) & Internasional (remote only) | P0 (Must Have) |

## 4. Non-Goals

- ❌ Auto-apply ke lowongan (pengguna apply sendiri)
- ❌ Graphical User Interface (UI)
- ❌ Mobile app
- ❌ Paid API untuk scraping (semua free/self-hosted)
- ❌ Penyimpanan database eksternal (hanya Google Sheets + file lokal)
- ❌ Notifikasi real-time / push notification

---

## 5. User Stories

### 5.1 Konfigurasi & Setup
- **US-01:** Sebagai pengguna, saya ingin mengatur profil saya (CV, posisi target, pendidikan minimum) melalui file config YAML agar aplikasi memahami kebutuhan saya.
- **US-02:** Sebagai pengguna, saya ingin bisa menambah/menghapus sumber lowongan dari config tanpa mengubah kode.
- **US-03:** Sebagai pengguna, saya ingin mengatur kriteria filter: tipe pekerjaan (onsite/remote/hybrid), lokasi, dan minimal pendidikan.

### 5.2 Pencarian Lowongan
- **US-04:** Sebagai pengguna, ketika saya menjalankan `python main.py hunt`, semua sumber aktif diproses secara otomatis.
- **US-05:** Sebagai pengguna, saya ingin hasil pencarian dari platform seperti Glints, LinkedIn, Kalibrr, dan career page perusahaan.
- **US-06:** Sebagai pengguna, saya ingin lowongan "tersembunyi" ditemukan via Google Dork dan teknik OSINT lainnya.
- **US-07:** Sebagai pengguna, saya tidak ingin lowongan yang sama muncul dua kali di spreadsheet saya.

### 5.3 Pencatatan ke Google Sheets
- **US-08:** Sebagai pengguna, setiap lowongan yang ditemukan dicatat otomatis dengan: nama perusahaan, posisi, link, sumber platform, tanggal/waktu, tipe kerja, pendidikan minimum, dan status awal.
- **US-09:** Sebagai pengguna, saya ingin bisa melihat semua lowongan dalam satu Google Spreadsheet yang terorganisir.

### 5.4 Generate Dokumen
- **US-10:** Sebagai pengguna, ketika saya menjalankan `python main.py generate --job-id <ID>`, sistem membuat surat lamaran yang disesuaikan dengan posisi & perusahaan tersebut.
- **US-11:** Sebagai pengguna, surat lamaran yang dihasilkan harus menyebutkan dari mana informasi lowongan tersebut didapat (sumber platform).
- **US-12:** Sebagai pengguna, saya bisa meminta CV saya disesuaikan (tailored) untuk posisi tertentu.
- **US-13:** Sebagai pengguna, dokumen yang dihasilkan tersimpan dalam folder terorganisir berdasarkan perusahaan dan posisi.

### 5.5 Filter & Matching
- **US-14:** Sebagai pengguna, saya ingin hanya lowongan yang relevan dengan profil saya yang dicatat (berdasarkan skill match dengan CV).
- **US-15:** Sebagai pengguna, saya ingin filter khusus: lowongan internasional HANYA yang remote; lowongan Indonesia boleh onsite/hybrid/remote.

---

## 6. Functional Requirements

### 6.1 Konfigurasi Sistem (`config/config.yaml`)

```yaml
profile:
  name: "Nama Lengkap"
  email: "email@example.com"
  phone: "+62xxx"
  location: "Kota, Indonesia"
  cv_path: "config/cv.md"
  languages: ["Indonesian", "English"]

search:
  positions:               # Daftar posisi yang dicari
    - "Software Engineer"
    - "Backend Developer"
    - "Data Analyst"
    - "UI/UX Designer"
  education_levels:        # SMA, D3, S1, S2
    - "SMA"
    - "D3"
    - "S1"
  keywords_include:        # Keyword tambahan untuk memperluas pencarian
    - "python"
    - "remote"
    - "junior"
  keywords_exclude:        # Keyword untuk difilter keluar
    - "senior 5+ years"
    - "managerial"
  work_types:
    indonesia:
      allowed: ["onsite", "hybrid", "remote"]
    international:
      allowed: ["remote"]   # HANYA remote untuk internasional
  locations_indonesia:
    - "Jakarta"
    - "Surabaya"
    - "Yogyakarta"
    - "Remote"
  min_match_score: 0.5     # Minimum relevansi (0.0 - 1.0)

sources:
  platforms:               # Platform job board
    glints: true
    linkedin: true
    kalibrr: true
    jobstreet: true
    indeed: true
    karir_com: true
    jobs_id: true
    loker_id: true
    remote_ok: true        # Internasional remote
    we_work_remotely: true # Internasional remote
    fiverr: false          # Untuk freelance, off by default
    upwork: false
  career_pages:            # Career page langsung perusahaan
    tokopedia: true
    shopee: true
    gojek: true
    traveloka: true
    bukalapak: true
    blibli: true
    grab: true
    ovo: true
    dana: true
    tiket_com: true
    google: false          # Internasional (remote only)
    meta: false
    youtube: false
    microsoft: false
  osint:
    google_dork: true      # Google Dork search
    telegram_groups: true  # Grup Telegram lowongan kerja
    github_jobs: true      # GitHub repositories yang posting job
    twitter_x: false       # Optional
  
llm:
  provider: "ollama"
  base_url: "http://localhost:11434"
  model_fast: "qwen2.5:3b"        # Untuk filtering & matching (GPU)
  model_quality: "qwen2.5:7b"     # Untuk cover letter & CV (hybrid)
  temperature: 0.7
  timeout: 120

google_sheets:
  credentials_path: "config/google-credentials.json"
  spreadsheet_id: "YOUR_SPREADSHEET_ID_HERE"
  sheet_jobs: "Lowongan"
  sheet_documents: "Dokumen"
  sheet_stats: "Statistik"

output:
  cover_letters_dir: "output/cover_letters"
  tailored_cvs_dir: "output/tailored_cvs"
  format: "docx"          # docx atau md
  language_auto: true     # Otomatis sesuaikan bahasa dengan perusahaan

deduplication:
  enabled: true
  hash_fields: ["company", "position", "link"]  # Field untuk deteksi duplikat
  cache_file: "data/seen_jobs.json"

logging:
  level: "INFO"
  log_file: "logs/jobhunter.log"
  max_file_size_mb: 10
```

### 6.2 Sumber Scraping — Detail

#### Platform Job Board
| Platform | URL | Metode | Catatan |
|----------|-----|--------|---------|
| Glints | glints.com/id | Playwright (JS-heavy) | Filter: Indonesia |
| LinkedIn | linkedin.com/jobs | Playwright + Cookies | Rate limit aware |
| Kalibrr | kalibrr.com | Requests + BS4 | API tersedia |
| JobStreet | jobstreet.co.id | Playwright | Indonesia focused |
| Indeed ID | id.indeed.com | Playwright | |
| Karir.com | karir.com | Requests + BS4 | |
| Jobs.id | jobs.id | Requests + BS4 | |
| Remote OK | remoteok.com | JSON API public | Internasional |
| We Work Remotely | weworkremotely.com | Requests + BS4 | Internasional |

#### Career Pages Perusahaan Indonesia
| Perusahaan | URL Career | Metode |
|------------|-----------|--------|
| Tokopedia | tokopedia.com/careers | Playwright |
| Shopee | careers.shopee.co.id | Playwright |
| Gojek | gojek.com/careers | Playwright |
| Traveloka | traveloka.com/en-id/careers | Requests |
| Bukalapak | careers.bukalapak.com | Requests |
| Blibli | blibli.com/page/karir | Playwright |
| Grab | grab.com/id/careers | Playwright |
| OVO | ovo.id/careers | Requests |
| DANA | dana.id/career | Requests |
| Tiket.com | tiket.com/careers | Playwright |

#### OSINT Techniques
| Teknik | Implementasi | Target |
|--------|-------------|--------|
| Google Dork | `"lowongan" OR "hiring" site:*.co.id/career filetype:html` | Career pages tersembunyi |
| Google Dork | `"we are hiring" "apply now" "{posisi}" Indonesia` | Postingan informal |
| Telegram Scraper | Grup: @lokerid, @lowongankerjaID, dll | Lowongan informal |
| GitHub Scraper | Search repo dengan "hiring", "job opening" | Tech jobs |
| Google Jobs | Scrape hasil Google Jobs agregasi | Agregasi |

### 6.3 Struktur Google Sheets

#### Sheet 1: "Lowongan"
| Kolom | Tipe | Keterangan |
|-------|------|-----------|
| ID | String | UUID unik (JH-YYYYMMDD-XXXX) |
| Tanggal | Date | Tanggal ditemukan |
| Waktu | Time | Jam:Menit:Detik |
| Platform/Sumber | String | Glints, LinkedIn, Tokopedia Career, Google Dork, dll |
| Perusahaan | String | Nama perusahaan |
| Posisi | String | Nama posisi/jabatan |
| Link Lamaran | URL | Link langsung ke lowongan |
| Lokasi | String | Kota atau "Remote" |
| Tipe Kerja | String | Onsite / Remote / Hybrid |
| Pendidikan Min | String | SMA / D3 / S1 / S2 |
| Gaji (jika ada) | String | Range gaji jika disebutkan |
| Match Score | Float | 0.0 - 1.0 (relevansi dengan profil) |
| Tenggat Waktu | Date | Deadline (jika ada) |
| Bahasa Lamaran | String | Indonesia / English |
| Status | String | Baru / Dilamar / Ditolak / Proses / Disimpan |
| Surat Lamaran | String | Path file surat lamaran |
| CV Tailored | String | Path file CV yang disesuaikan |
| Catatan | String | Catatan manual pengguna |

#### Sheet 2: "Dokumen"
| Kolom | Tipe | Keterangan |
|-------|------|-----------|
| Job ID | String | Referensi ke Sheet Lowongan |
| Tanggal Generate | DateTime | Waktu dokumen dibuat |
| Tipe Dokumen | String | Surat Lamaran / CV Tailored |
| File Path | String | Path file lokal |
| Model Digunakan | String | Nama model Ollama |
| Waktu Generate (detik) | Int | Durasi generasi |

#### Sheet 3: "Statistik"
- Total lowongan ditemukan per sesi
- Breakdown per platform
- Total dokumen dihasilkan
- Match score rata-rata

### 6.4 Command Line Interface

```bash
# Jalankan pencarian penuh semua sumber aktif
python main.py hunt

# Jalankan hanya platform tertentu
python main.py hunt --source glints linkedin

# Jalankan hanya career pages
python main.py hunt --type career-pages

# Jalankan hanya OSINT
python main.py hunt --type osint

# Generate surat lamaran untuk job ID tertentu
python main.py generate --job-id JH-20260609-0001 --type cover-letter

# Generate CV tailored untuk job ID tertentu
python main.py generate --job-id JH-20260609-0001 --type cv

# Generate keduanya sekaligus
python main.py generate --job-id JH-20260609-0001 --type all

# Lihat lowongan terbaru (tampil di terminal)
python main.py list --limit 20

# Lihat lowongan dengan filter
python main.py list --status baru --min-score 0.7

# Update status lowongan
python main.py update --job-id JH-20260609-0001 --status dilamar

# Test koneksi Ollama dan Google Sheets
python main.py test

# Tampilkan statistik sesi terakhir
python main.py stats
```

### 6.5 Surat Lamaran — Requirements

Surat lamaran yang dihasilkan harus:
- ✅ Disesuaikan per perusahaan dan posisi
- ✅ Menyebutkan sumber informasi lowongan (platform/website)
- ✅ Menyesuaikan bahasa (Indonesia untuk perusahaan lokal, English untuk internasional)
- ✅ Mencantumkan skills yang relevan dari CV sesuai posisi
- ✅ Format profesional dan siap kirim
- ✅ Disimpan dalam format `.docx` (default) atau `.md`
- ✅ Penamaan file: `{Perusahaan}_{Posisi}_{Tanggal}_cover_letter.docx`

### 6.6 CV Tailoring — Requirements

CV yang di-tailor harus:
- ✅ Berdasarkan CV master yang disimpan di `config/cv.md`
- ✅ Menyesuaikan urutan dan penekanan skill sesuai job description
- ✅ Menambahkan/menyesuaikan ringkasan profesional
- ✅ Tidak menambahkan informasi palsu (hanya reorganisasi)
- ✅ Disimpan terpisah, tidak mengubah CV master
- ✅ Penamaan file: `{Perusahaan}_{Posisi}_{Tanggal}_cv.docx`

---

## 7. Non-Functional Requirements

| Kategori | Requirement |
|----------|------------|
| **Performance** | 1 sesi hunt komplit (semua sumber) selesai < 30 menit |
| **Reliability** | Jika 1 sumber gagal, sumber lain tetap berjalan (fail-safe) |
| **Rate Limiting** | Delay antar request: 2-5 detik random untuk menghindari block |
| **Retry Logic** | Otomatis retry 3x jika request gagal |
| **Logging** | Semua aktivitas tercatat di file log dengan level INFO/ERROR |
| **Deduplication** | Tidak ada duplikat dalam Google Sheets |
| **Privacy** | Tidak ada data dikirim ke server eksternal kecuali Google Sheets |
| **Portability** | Semua dependency di `requirements.txt`, mudah di-setup ulang |
| **Offline-friendly** | LLM berjalan lokal, hanya Google Sheets butuh internet |

---

## 8. Batasan & Asumsi

- Scraping tunduk pada Terms of Service masing-masing platform; gunakan dengan bijak (rate limiting).
- LinkedIn memiliki anti-scraping yang ketat; implementasi menggunakan sesi cookie manual.
- Google Dork menggunakan SerpAPI free tier atau scraping langsung dengan delay.
- Model LLM lokal memerlukan Ollama berjalan sebelum perintah `generate` dijalankan.
- Pengguna bertanggung jawab penuh atas penggunaan aplikasi dan kepatuhan terhadap ToS platform.

---

## 9. Deliverable & Success Metrics

| Metrik | Target |
|--------|--------|
| Jumlah lowongan per sesi | > 50 lowongan relevan |
| Waktu generate surat lamaran | < 3 menit per dokumen |
| Akurasi deduplication | 100% (tidak ada duplikat di Sheets) |
| Keberhasilan scraping per source | > 80% success rate |
| Kualitas surat lamaran (subjektif) | Siap kirim tanpa edit besar |
