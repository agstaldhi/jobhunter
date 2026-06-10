import sys
import os

# Add workspace directory to python path
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from src.utils.config_loader import load_config
from src.integrations.sheets_client import SheetsClient

def read():
    print("Membaca konfigurasi...")
    config = load_config()
    print("Membuka Sheets Client...")
    client = SheetsClient(
        config['google_sheets']['credentials_path'],
        config['google_sheets']['spreadsheet_id']
    )
    print("Mendapatkan data lowongan dari Google Sheets...")
    jobs = client.get_jobs(limit=100)
    print(f"\n[Jumlah baris terdeteksi: {len(jobs)}]")
    for idx, j in enumerate(jobs):
        print(f"{idx+1}. ID: {j['job_id']} | Perusahaan: {j['company']} | Posisi: {j['position']} | Status: {j['status']}")

if __name__ == "__main__":
    read()
