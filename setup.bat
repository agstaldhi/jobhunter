@echo off
echo ===== JobHunter CLI Setup =====

echo [1/5] Mengecek Python...
python --version
if errorlevel 1 (
    echo ERROR: Python tidak ditemukan. Silakan unduh dan pasang dari python.org (aktifkan 'Add to PATH').
    pause & exit
)

echo [2/5] Memasang dependencies...
pip install -r requirements.txt
if errorlevel 1 (
    echo WARNING: Instalasi dependencies ada yang gagal. Pastikan koneksi internet stabil.
)

echo [3/5] Memasang browser Playwright...
python -m playwright install chromium
if errorlevel 1 (
    echo WARNING: Gagal memasang browser Playwright Chromium. Anda dapat menjalankannya manual nanti via: 'python -m playwright install chromium'
)

echo [4/5] Mengecek Ollama...
ollama --version >nul 2>&1
if errorlevel 1 (
    echo WARNING: Ollama tidak terdeteksi berjalan pada sistem Windows Anda. Silakan unduh dan jalankan dari ollama.com
) else (
    echo Ollama terdeteksi. Mengunduh model pendukung (proses ini membutuhkan waktu)...
    echo Mengunduh qwen2.5:3b...
    ollama pull qwen2.5:3b
    echo Mengunduh qwen2.5:7b...
    ollama pull qwen2.5:7b
)

echo [5/5] Membuat folder-folder output...
if not exist "config" mkdir config
if not exist "output\cover_letters" mkdir output\cover_letters
if not exist "output\tailored_cvs" mkdir output\tailored_cvs
if not exist "data" mkdir data
if not exist "logs" mkdir logs

echo.
echo ===== Setup Selesai! =====
echo Langkah selanjutnya:
echo 1. Google Sheets ID sudah terkonfigurasi di config/config.yaml.
echo 2. Anda telah memiliki CV S1 (config/cv_s1.md) dan CV SMA (config/cv_sma.md).
echo 3. Jalankan pengujian integrasi dengan perintah:
echo    python main.py test
echo.
pause
