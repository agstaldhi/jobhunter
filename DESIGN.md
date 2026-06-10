# Technical Design Document
## JobHunter CLI — Architecture & Implementation Guide

**Versi:** 1.0.0  
**Tanggal:** 2026-06-09  
**Stack:** Python 3.11+ | Ollama | Google Sheets API | Playwright

---

## 1. Tech Stack Justification

| Komponen | Teknologi | Alasan |
|----------|-----------|--------|
| Bahasa utama | **Python 3.11+** | Ekosistem terbaik untuk scraping, AI, dan Google API |
| Browser automation | **Playwright** | Lebih cepat & stabil dari Selenium, async support |
| Static scraping | **httpx + BeautifulSoup4** | Lightweight untuk halaman non-JS |
| Local LLM | **Ollama + ollama-python** | Mudah setup, support GPU partial offload |
| Google Sheets | **google-api-python-client** | Official Google API |
| Config | **PyYAML** | Mudah dibaca & diedit manusia |
| CLI | **Click** | Clean CLI framework untuk Python |
| Document output | **python-docx** | Generate file .docx tanpa MS Office |
| Scheduling (opsional) | **Windows Task Scheduler** | Native Windows, tidak perlu library tambahan |
| Logging | **Loguru** | Lebih informatif dari built-in logging |
| Deduplication | **JSON cache + hashlib** | Ringan, tidak butuh database |

---

## 2. Rekomendasi Model Ollama

> ⚠️ Hardware Anda: GTX 1060 3GB VRAM + 16GB RAM + i3 10105F

### Model yang Direkomendasikan

| Model | VRAM | Kecepatan | Kualitas | Fungsi |
|-------|------|-----------|----------|--------|
| `qwen2.5:3b` | ~2GB (fit GPU ✅) | Cepat (~15 tok/s) | Baik | Filtering, matching, analisis cepat |
| `qwen2.5:7b` | ~4.5GB (hybrid GPU+CPU) | Sedang (~4-6 tok/s) | Sangat Baik | Cover letter, CV tailoring |
| `phi3:mini` | ~2GB (fit GPU ✅) | Cepat | Baik | Alternatif qwen2.5:3b |
| `mistral:7b` | ~4.5GB (hybrid) | Sedang | Baik (English) | Alternatif untuk lamaran English |

### Strategi Dual-Model (Recommended)
```
Tugas ringan (filtering, scoring) → qwen2.5:3b  [GPU, cepat]
Tugas berat (nulis surat, tailoring CV) → qwen2.5:7b  [GPU+CPU hybrid, lebih lambat tapi kualitas lebih baik]
```

### Instalasi Model
```bash
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b
```

---

## 3. Arsitektur Sistem

```
┌─────────────────────────────────────────────────────────────┐
│                        CLI Entry Point                       │
│                     python main.py <cmd>                     │
└─────────────────┬───────────────────────────────────────────┘
                  │
        ┌─────────▼─────────┐
        │   Orchestrator    │  ← Koordinasi semua modul
        │   (main.py)       │
        └──┬────┬─────┬─────┘
           │    │     │
    ┌──────▼─┐ ┌▼──────┐ ┌──▼──────────┐
    │Scraper │ │Filter │ │  Generator  │
    │Manager │ │Engine │ │  (LLM)      │
    └──┬─────┘ └───┬───┘ └─────┬───────┘
       │           │           │
  ┌────▼────┐  ┌───▼───┐  ┌───▼────────┐
  │Scrapers │  │Dedup  │  │Ollama      │
  │(per src)│  │Cache  │  │Client      │
  └────┬────┘  └───┬───┘  └───┬────────┘
       │           │          │
       └─────┬─────┘          │
             │                │
      ┌──────▼──────┐  ┌──────▼──────┐
      │Google Sheets│  │File Output  │
      │   Writer    │  │(.docx/.md)  │
      └─────────────┘  └─────────────┘
```

---

## 4. Struktur Direktori Lengkap

```
job-hunter/
│
├── main.py                      # CLI entry point
│
├── config/
│   ├── config.yaml              # Konfigurasi utama (EDIT INI)
│   ├── cv.md                    # CV master dalam format Markdown
│   ├── google-credentials.json  # Google Service Account key
│   └── sources/
│       ├── career_pages.yaml    # URL career pages perusahaan
│       ├── telegram_groups.yaml # Daftar grup Telegram
│       └── osint_dorks.yaml     # Template Google Dork queries
│
├── src/
│   ├── __init__.py
│   │
│   ├── scrapers/                # Satu file per sumber
│   │   ├── __init__.py
│   │   ├── base.py              # Abstract base class scraper
│   │   ├── platforms/
│   │   │   ├── glints.py
│   │   │   ├── linkedin.py
│   │   │   ├── kalibrr.py
│   │   │   ├── jobstreet.py
│   │   │   ├── indeed.py
│   │   │   ├── karir_com.py
│   │   │   ├── remote_ok.py
│   │   │   └── we_work_remotely.py
│   │   ├── career_pages/
│   │   │   ├── tokopedia.py
│   │   │   ├── shopee.py
│   │   │   ├── gojek.py
│   │   │   └── generic.py      # Generic career page scraper (configurable)
│   │   └── osint/
│   │       ├── google_dork.py  # Google Dork queries
│   │       ├── telegram.py     # Telegram group scraper
│   │       └── github_jobs.py  # GitHub job hunting
│   │
│   ├── processors/
│   │   ├── __init__.py
│   │   ├── deduplicator.py     # Hash-based dedup
│   │   ├── filter.py           # Filter by criteria (education, work type, dll)
│   │   ├── scorer.py           # Match score CV vs job desc (via LLM)
│   │   └── parser.py           # Standardize job data dari berbagai format
│   │
│   ├── generators/
│   │   ├── __init__.py
│   │   ├── cover_letter.py     # Cover letter generator
│   │   ├── cv_tailor.py        # CV tailoring
│   │   └── doc_writer.py       # Export ke .docx via python-docx
│   │
│   ├── integrations/
│   │   ├── __init__.py
│   │   ├── ollama_client.py    # Wrapper Ollama API
│   │   └── sheets_client.py    # Google Sheets read/write
│   │
│   └── utils/
│       ├── __init__.py
│       ├── config_loader.py    # Load & validate config.yaml
│       ├── id_generator.py     # Generate Job ID (JH-YYYYMMDD-XXXX)
│       ├── rate_limiter.py     # Random delay + retry logic
│       └── logger.py           # Loguru setup
│
├── templates/
│   ├── cover_letter_id.md      # Template surat lamaran Indonesia
│   ├── cover_letter_en.md      # Template surat lamaran English
│   └── cv_template.md          # Template CV terstruktur
│
├── output/
│   ├── cover_letters/
│   │   └── {Perusahaan}_{Posisi}_{Date}/
│   │       └── cover_letter.docx
│   └── tailored_cvs/
│       └── {Perusahaan}_{Posisi}_{Date}/
│           └── cv_tailored.docx
│
├── data/
│   ├── seen_jobs.json           # Cache deduplication (auto-generated)
│   └── sessions/
│       └── session_{date}.json  # Log per sesi (auto-generated)
│
├── logs/
│   └── jobhunter.log           # Log file (auto-generated)
│
├── requirements.txt
├── setup.bat                   # Windows setup script
└── README.md
```

---

## 5. Detail Implementasi Per Modul

### 5.1 Base Scraper (`src/scrapers/base.py`)

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
import datetime

@dataclass
class JobListing:
    """Standardized job data structure"""
    company: str
    position: str
    link: str
    source_platform: str
    location: str
    work_type: str          # onsite | remote | hybrid
    education_min: str      # SMA | D3 | S1 | S2 | Not specified
    salary_range: Optional[str]
    deadline: Optional[datetime.date]
    job_description: str    # Full JD untuk LLM scoring
    language: str           # id | en
    found_at: datetime.datetime = None
    job_id: str = None
    match_score: float = 0.0

class BaseScraper(ABC):
    def __init__(self, config: dict):
        self.config = config
        self.rate_limiter = RateLimiter(min_delay=2, max_delay=5)
    
    @abstractmethod
    async def scrape(self, keywords: list[str]) -> list[JobListing]:
        """Scrape job listings. Must be implemented per source."""
        pass
    
    @abstractmethod
    def parse_listing(self, raw_data) -> JobListing:
        """Parse raw scraped data into JobListing."""
        pass
    
    async def safe_scrape(self, keywords: list[str]) -> list[JobListing]:
        """Wrapper dengan error handling & retry"""
        for attempt in range(3):
            try:
                return await self.scrape(keywords)
            except Exception as e:
                logger.error(f"{self.__class__.__name__} failed (attempt {attempt+1}): {e}")
                if attempt == 2:
                    return []  # Fail gracefully
```

### 5.2 Filter Engine (`src/processors/filter.py`)

Filter berlapis yang diaplikasikan secara berurutan:

```
Input: list[JobListing]
       │
       ├─ Layer 1: Deduplication (hash check vs seen_jobs.json)
       ├─ Layer 2: Work Type Filter
       │           (Indonesia: onsite/hybrid/remote ✓)
       │           (International: HANYA remote ✓)
       ├─ Layer 3: Education Filter
       │           (Jika JD mensyaratkan S2 tapi config max S1 → skip)
       ├─ Layer 4: Keyword Filter
       │           (include keywords match, exclude keywords → skip)
       ├─ Layer 5: LLM Scoring (qwen2.5:3b)
       │           (Match score CV vs JD, threshold dari config)
       └─ Output: list[JobListing] (filtered & scored)
```

### 5.3 Ollama Client (`src/integrations/ollama_client.py`)

```python
import ollama

class OllamaClient:
    def __init__(self, config):
        self.base_url = config['llm']['base_url']
        self.model_fast = config['llm']['model_fast']      # qwen2.5:3b
        self.model_quality = config['llm']['model_quality'] # qwen2.5:7b
        self.client = ollama.Client(host=self.base_url)
    
    def score_job_match(self, cv_text: str, job_description: str) -> float:
        """Gunakan model cepat untuk scoring"""
        prompt = f"""
        Berikan skor relevansi antara CV dan deskripsi pekerjaan ini.
        Balas HANYA dengan angka desimal antara 0.0 sampai 1.0.
        
        CV: {cv_text[:2000]}
        Job Description: {job_description[:2000]}
        
        Skor:
        """
        response = self.client.generate(model=self.model_fast, prompt=prompt)
        try:
            return float(response['response'].strip())
        except:
            return 0.5
    
    def generate_cover_letter(self, context: dict) -> str:
        """Gunakan model quality untuk surat lamaran"""
        prompt = self._build_cover_letter_prompt(context)
        response = self.client.generate(
            model=self.model_quality,
            prompt=prompt,
            options={"temperature": 0.7, "num_predict": 1000}
        )
        return response['response']
    
    def tailor_cv(self, cv_text: str, job_description: str, position: str) -> str:
        """Reorganisasi CV untuk posisi tertentu"""
        prompt = f"""
        Kamu adalah career coach profesional. 
        Tugas: Sesuaikan CV berikut untuk posisi "{position}" tanpa menambahkan informasi palsu.
        Hanya reorganisasi, highlight skill yang relevan, dan sesuaikan ringkasan profesional.
        
        JOB DESCRIPTION: {job_description}
        
        CV ORIGINAL:
        {cv_text}
        
        OUTPUT: CV yang sudah disesuaikan dalam format Markdown yang sama.
        """
        response = self.client.generate(
            model=self.model_quality,
            prompt=prompt,
            options={"temperature": 0.3, "num_predict": 2000}
        )
        return response['response']
```

### 5.4 Cover Letter Generator — Prompt Template

```
Kamu adalah penulis surat lamaran profesional berpengalaman.

INSTRUKSI:
- Tulis surat lamaran untuk posisi {position} di {company}
- Bahasa: {language} (Indonesia/English)
- Nada: Profesional namun hangat
- Panjang: 3-4 paragraf
- WAJIB sebutkan bahwa informasi lowongan didapat dari: {source_platform}
- HANYA gunakan informasi dari CV yang diberikan, jangan tambahkan kebohongan
- Highlight skills yang PALING RELEVAN dengan job description ini

DATA PELAMAR (dari CV):
{cv_relevant_sections}

JOB DESCRIPTION:
{job_description}

COMPANY INFO:
Perusahaan: {company}
Posisi: {position}
Sumber Info: {source_platform}
Tanggal Ditemukan: {found_date}

FORMAT OUTPUT:
[Tempat, Tanggal]
[Salam Pembuka]
[Paragraf 1: Perkenalan & posisi yang dilamar + sumber info]
[Paragraf 2: Mengapa cocok - skill & pengalaman relevan]
[Paragraf 3: Motivasi & value yang dibawa]
[Penutup & Tanda Tangan]
```

### 5.5 Google Sheets Writer (`src/integrations/sheets_client.py`)

```python
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials

class SheetsClient:
    SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
    
    def __init__(self, credentials_path: str, spreadsheet_id: str):
        creds = Credentials.from_service_account_file(credentials_path, scopes=self.SCOPES)
        self.service = build('sheets', 'v4', credentials=creds)
        self.spreadsheet_id = spreadsheet_id
    
    def append_job(self, job: JobListing) -> bool:
        """Append satu job listing ke sheet"""
        values = [[
            job.job_id,
            job.found_at.strftime('%Y-%m-%d'),
            job.found_at.strftime('%H:%M:%S'),
            job.source_platform,
            job.company,
            job.position,
            job.link,
            job.location,
            job.work_type,
            job.education_min,
            job.salary_range or '',
            f"{job.match_score:.2f}",
            str(job.deadline) if job.deadline else '',
            job.language,
            'Baru',  # Status awal
            '', '',  # Cover letter & CV paths (kosong dulu)
            ''       # Catatan
        ]]
        self.service.spreadsheets().values().append(
            spreadsheetId=self.spreadsheet_id,
            range='Lowongan!A:R',
            valueInputOption='RAW',
            body={'values': values}
        ).execute()
    
    def update_status(self, job_id: str, status: str, doc_paths: dict = None):
        """Update status dan path dokumen berdasarkan Job ID"""
        # Find row by job_id, update status column
        pass
    
    def job_exists(self, job_hash: str) -> bool:
        """Check apakah job sudah ada (untuk dedup)"""
        pass
```

### 5.6 Deduplication System

```python
import hashlib, json

class Deduplicator:
    def __init__(self, cache_file: str):
        self.cache_file = cache_file
        self.seen_hashes = self._load_cache()
    
    def _hash_job(self, job: JobListing) -> str:
        """Hash berdasarkan company + position + link"""
        raw = f"{job.company.lower()}|{job.position.lower()}|{job.link}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]
    
    def is_duplicate(self, job: JobListing) -> bool:
        return self._hash_job(job) in self.seen_hashes
    
    def mark_seen(self, job: JobListing):
        hash_val = self._hash_job(job)
        self.seen_hashes.add(hash_val)
        self._save_cache()
    
    def _load_cache(self) -> set:
        try:
            with open(self.cache_file) as f:
                return set(json.load(f))
        except FileNotFoundError:
            return set()
    
    def _save_cache(self):
        with open(self.cache_file, 'w') as f:
            json.dump(list(self.seen_hashes), f)
```

### 5.7 OSINT — Google Dork Implementation

```python
# Template Google Dork queries (config/sources/osint_dorks.yaml)
dorks:
  career_pages:
    - 'site:*.co.id/careers "{position}" "apply"'
    - 'site:*.com/karir "{position}" "lamar"'
    - 'inurl:career OR inurl:karir "{position}" Indonesia 2026'
    
  informal_postings:
    - '"{position}" "hiring" "Indonesia" -site:linkedin.com -site:glints.com'
    - '"lowongan {position}" "kirim cv" filetype:pdf OR filetype:html'
    
  remote_international:
    - '"{position}" "remote" "work from anywhere" 2026'
    - 'site:github.com "hiring" "{position}" "remote"'
```

```python
# Implementasi via Google Custom Search API (free tier: 100 req/day)
# ATAU scraping google.com dengan delay panjang (30 detik antar query)

class GoogleDorkScraper(BaseScraper):
    async def scrape(self, keywords: list[str]) -> list[JobListing]:
        results = []
        for position in keywords:
            for dork_template in self.dork_templates:
                query = dork_template.format(position=position)
                raw_results = await self._google_search(query)
                for result in raw_results:
                    job = self._extract_from_search_result(result, position)
                    if job:
                        results.append(job)
                await asyncio.sleep(random.uniform(20, 40))  # Anti-ban delay
        return results
```

---

## 6. Data Flow — Hunt Session

```
1. User: python main.py hunt
         │
2. Load config.yaml → validate
         │
3. Load CV dari config/cv.md
         │
4. Build keyword list dari config (positions × education_levels × keywords)
         │
5. Initialize Scraper Manager
   ├── Platform scrapers (Glints, LinkedIn, dll) → async concurrent
   ├── Career page scrapers → async concurrent  
   └── OSINT scrapers → sequential (rate limit)
         │
6. Collect all raw JobListings
         │
7. Filter Pipeline:
   ├── Dedup check (hash vs cache)
   ├── Work type filter (Indonesia: any, International: remote only)
   ├── Education filter
   ├── Keyword include/exclude filter
   └── LLM scoring (qwen2.5:3b) → filter by min_match_score
         │
8. For each passing job:
   ├── Generate Job ID
   ├── Append to Google Sheets (Sheet "Lowongan")
   ├── Update dedup cache
   └── Log to console + file
         │
9. Print summary: "Ditemukan X lowongan baru dari Y sumber"
```

---

## 7. Data Flow — Generate Session

```
1. User: python main.py generate --job-id JH-20260609-0001 --type all
         │
2. Fetch job data dari Google Sheets by Job ID
         │
3. Load CV master dari config/cv.md
         │
4. Ollama health check (is it running?)
         │
5. [COVER LETTER]
   ├── Detect bahasa (Indonesia/English dari job.language)
   ├── Load template yang sesuai
   ├── Build prompt dengan context lengkap
   ├── Generate via qwen2.5:7b
   ├── Post-process (format, header, tanda tangan)
   ├── Export ke .docx (python-docx)
   └── Save ke output/cover_letters/{company}_{position}_{date}/
         │
6. [CV TAILORED]
   ├── Build tailoring prompt
   ├── Generate via qwen2.5:7b
   ├── Parse output markdown
   ├── Export ke .docx
   └── Save ke output/tailored_cvs/{company}_{position}_{date}/
         │
7. Update Google Sheets:
   ├── Sheet "Lowongan": isi kolom "Surat Lamaran" & "CV Tailored" dengan path file
   └── Sheet "Dokumen": tambah 2 baris baru
         │
8. Print: "✅ Dokumen siap di: output/cover_letters/..."
```

---

## 8. Setup Requirements — Yang Perlu Disiapkan

### 8.1 Software

| Software | Versi | Link | Catatan |
|----------|-------|------|---------|
| Python | 3.11+ | python.org | Centang "Add to PATH" saat install |
| Ollama | Latest | ollama.com | Install di Windows |
| Git | Latest | git-scm.com | Opsional tapi direkomendasikan |

### 8.2 Python Packages (`requirements.txt`)

```
# Scraping
playwright==1.44.0
httpx==0.27.0
beautifulsoup4==4.12.3
lxml==5.2.2

# LLM
ollama==0.2.1

# Google
google-api-python-client==2.133.0
google-auth==2.29.0
google-auth-httplib2==0.2.0

# CLI & Config
click==8.1.7
pyyaml==6.0.1
python-dotenv==1.0.1

# Document Generation
python-docx==1.1.2
markdown==3.6

# Utilities
loguru==0.7.2
aiohttp==3.9.5
asyncio==3.4.3
tenacity==8.3.0      # Retry logic
rich==13.7.1          # Pretty terminal output
```

### 8.3 Google Cloud Setup (Step-by-Step)

```
1. Buka: console.cloud.google.com
2. Buat project baru: "JobHunter"
3. Enable APIs:
   - Google Sheets API
4. Buat Service Account:
   - IAM & Admin → Service Accounts → Create
   - Nama: "jobhunter-bot"
   - Role: Editor
   - Create Key → JSON → Download
   - Simpan sebagai: config/google-credentials.json
5. Buat Google Spreadsheet baru di Google Sheets
6. Share spreadsheet ke email service account
   (format: jobhunter-bot@{project-id}.iam.gserviceaccount.com)
   dengan role: Editor
7. Copy Spreadsheet ID dari URL:
   docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit
8. Paste ke config/config.yaml → google_sheets.spreadsheet_id
```

### 8.4 Struktur Sheet yang Harus Dibuat Manual

Buat 3 tab/sheet dengan nama PERSIS:
- `Lowongan`
- `Dokumen`  
- `Statistik`

Di tab `Lowongan`, buat header di baris 1:
```
ID | Tanggal | Waktu | Platform/Sumber | Perusahaan | Posisi | Link Lamaran | Lokasi | Tipe Kerja | Pendidikan Min | Gaji | Match Score | Tenggat | Bahasa | Status | Surat Lamaran | CV Tailored | Catatan
```

### 8.5 CV Setup

Simpan CV Anda dalam format Markdown di `config/cv.md` dengan struktur:

```markdown
# NAMA LENGKAP
Email | Phone | Location | LinkedIn | GitHub

## RINGKASAN PROFESIONAL
[2-3 kalimat tentang diri Anda]

## SKILLS
### Technical Skills
- Python, JavaScript, SQL, dll

### Tools & Frameworks
- React, Django, dll

## PENGALAMAN KERJA
### Nama Perusahaan | Posisi | Bulan YYYY - Bulan YYYY
- Pencapaian 1
- Pencapaian 2

## PENDIDIKAN
### Nama Institusi | Jurusan | Tahun Lulus
- IPK: X.XX

## PROYEK
### Nama Proyek | Teknologi
- Deskripsi singkat
- Link (jika ada)

## SERTIFIKASI
- Nama Sertifikasi | Penerbit | Tahun
```

### 8.6 Windows Playwright Setup

```bash
pip install playwright
playwright install chromium
playwright install-deps
```

---

## 9. Setup Script (`setup.bat`)

```batch
@echo off
echo ===== JobHunter CLI Setup =====

echo [1/5] Mengecek Python...
python --version
if errorlevel 1 (
    echo ERROR: Python tidak ditemukan. Install dari python.org
    pause & exit
)

echo [2/5] Install dependencies...
pip install -r requirements.txt

echo [3/5] Install Playwright browsers...
playwright install chromium

echo [4/5] Mengecek Ollama...
ollama --version
if errorlevel 1 (
    echo WARNING: Ollama tidak ditemukan. Download dari ollama.com
) else (
    echo Ollama ditemukan. Pulling models...
    ollama pull qwen2.5:3b
    ollama pull qwen2.5:7b
)

echo [5/5] Membuat folder yang dibutuhkan...
mkdir config 2>nul
mkdir output\cover_letters 2>nul
mkdir output\tailored_cvs 2>nul
mkdir data 2>nul
mkdir logs 2>nul

echo.
echo ===== Setup Selesai! =====
echo Langkah selanjutnya:
echo 1. Isi config/config.yaml dengan data Anda
echo 2. Simpan CV di config/cv.md
echo 3. Taruh google-credentials.json di config/
echo 4. Jalankan: python main.py test
pause
```

---

## 10. Roadmap Pengembangan

### Phase 1 — Core (Minggu 1-2)
- [ ] Setup project & struktur direktori
- [ ] Config loader & validator
- [ ] Google Sheets client
- [ ] Ollama client (dual model)
- [ ] Base scraper class
- [ ] Deduplication system

### Phase 2 — Scrapers (Minggu 3-4)
- [ ] Glints scraper
- [ ] LinkedIn scraper
- [ ] Kalibrr scraper
- [ ] Career pages scraper (generic + spesifik perusahaan)
- [ ] Filter pipeline

### Phase 3 — LLM Integration (Minggu 5)
- [ ] Job matching scorer
- [ ] Cover letter generator (ID & EN)
- [ ] CV tailoring
- [ ] Document export (.docx)

### Phase 4 — OSINT & Polish (Minggu 6)
- [ ] Google Dork scraper
- [ ] Telegram group scraper
- [ ] CLI commands lengkap
- [ ] Error handling & retry
- [ ] Logging & stats

### Phase 5 — Testing & Fine-tuning
- [ ] Test semua scrapers
- [ ] Optimize prompt untuk cover letter
- [ ] Rate limiting tuning

---

## 11. Pertimbangan Keamanan

- `google-credentials.json` dan `config.yaml` (yang berisi data pribadi) **JANGAN** di-commit ke Git. Tambahkan ke `.gitignore`.
- Scraping LinkedIn memiliki risiko akun diblokir. Gunakan akun LinkedIn yang tidak terlalu penting, dan set delay tinggi (5-10 detik antar request).
- Google Dork: Jangan query terlalu sering. Maksimal 10-20 query per sesi dengan delay 30 detik antar query.
- Data CV Anda tersimpan lokal, tidak pernah dikirim ke server eksternal manapun (LLM berjalan lokal via Ollama).
