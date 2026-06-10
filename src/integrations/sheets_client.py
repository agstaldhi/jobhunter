import datetime
import os
from contextlib import contextmanager
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials
from src.utils.logger import logger
from src.utils.id_generator import generate_job_id

class SheetsClient:
    SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
    
    def __init__(self, credentials_path: str, spreadsheet_id: str):
        self.credentials_path = credentials_path
        self.spreadsheet_id = spreadsheet_id
        self.service = None
        self.lock_file = os.path.join('data', 'sheets_append.lock')
        self.last_append_skipped_duplicate = False
        self.existing_job_ids = set()
        self.existing_links = set()
        self.existing_comp_pos = set()
        self.append_count = 0
        self._connect()
        self.load_existing_jobs()

    def _connect(self):
        """Initializes Google Sheets API service."""
        try:
            creds = Credentials.from_service_account_file(self.credentials_path, scopes=self.SCOPES)
            self.service = build('sheets', 'v4', credentials=creds)
            logger.info("Google Sheets API service initialized.")
        except Exception as e:
            logger.error(f"Failed to initialize Google Sheets API service: {e}")
            raise e

    def test_connection(self) -> bool:
        """Verifies read/write access to the spreadsheet."""
        try:
            # Try to read the header row of 'Lowongan' sheet to verify access
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range='Lowongan!A1:R1'
            ).execute()
            logger.info(f"Google Sheets connection test passed. Header: {result.get('values', [])}")
            return True
        except Exception as e:
            logger.error(f"Google Sheets connection test failed: {e}")
            return False

    @contextmanager
    def _append_lock(self):
        """Serializes local append operations across JobHunter processes."""
        os.makedirs(os.path.dirname(self.lock_file), exist_ok=True)
        lock_handle = open(self.lock_file, 'a+', encoding='utf-8')
        try:
            lock_handle.seek(0)
            if not lock_handle.read(1):
                lock_handle.write('0')
                lock_handle.flush()
            lock_handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock_handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    lock_handle.seek(0)
                    msvcrt.locking(lock_handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        finally:
            lock_handle.close()

    def load_existing_jobs(self):
        """Loads all existing job links and company+position combinations from the sheet to cache them."""
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range='Lowongan!A2:G'
            ).execute()
            rows = result.get('values', [])
            job_ids = set()
            links = set()
            comp_pos = set()
            for row in rows:
                if not row:
                    continue
                # Ensure row has ID, company, position, and link columns.
                while len(row) < 7:
                    row.append('')
                
                job_id = row[0].strip()
                company = row[4].strip().lower()
                position = row[5].strip().lower()
                link = row[6].strip().lower()
                
                if job_id:
                    job_ids.add(job_id)
                if link:
                    links.add(link)
                if company and position:
                    comp_pos.add(f"{company}|{position}")
            self.existing_job_ids = job_ids
            self.existing_links = links
            self.existing_comp_pos = comp_pos
            logger.info(f"Loaded {len(self.existing_links)} links and {len(self.existing_comp_pos)} company-position pairs from Sheets for duplicate checking.")
        except Exception as e:
            logger.error(f"Failed to load existing jobs for duplicate check: {e}")

    def is_duplicate(self, job) -> bool:
        """Checks if a job already exists in Google Sheets by link or company+position."""
        link_clean = job.link.strip().lower()
        company_clean = job.company.strip().lower()
        position_clean = job.position.strip().lower()
        
        if link_clean in self.existing_links:
            return True
            
        comp_pos_key = f"{company_clean}|{position_clean}"
        if comp_pos_key in self.existing_comp_pos:
            return True
            
        return False

    def _ensure_unique_job_id(self, job) -> None:
        """Regenerates job_id inside the append lock if another process used it first."""
        if job.job_id and job.job_id not in self.existing_job_ids:
            return
        counter = len(self.existing_job_ids) + 1
        while True:
            candidate = generate_job_id(counter)
            if candidate not in self.existing_job_ids:
                job.job_id = candidate
                return
            counter += 1

    def append_job(self, job) -> bool:
        """Appends a single JobListing to the 'Lowongan' sheet."""
        try:
            self.last_append_skipped_duplicate = False
            with self._append_lock():
                if self.append_count >= 50 or not self.existing_job_ids:
                    logger.info("Reloading existing jobs cache from Sheets (threshold reached or cache empty)...")
                    self.load_existing_jobs()
                    self.append_count = 0
                
                if self.is_duplicate(job):
                    self.last_append_skipped_duplicate = True
                    logger.info(f"Skipped duplicate job during locked append: '{job.position}' at '{job.company}'.")
                    return False

                self._ensure_unique_job_id(job)

                # Parse dates safely
                found_date = job.found_at.strftime('%Y-%m-%d') if job.found_at else datetime.datetime.now().strftime('%Y-%m-%d')
                found_time = job.found_at.strftime('%H:%M:%S') if job.found_at else datetime.datetime.now().strftime('%H:%M:%S')
                deadline_str = str(job.deadline) if job.deadline else ''
                
                values = [[
                    job.job_id,
                    found_date,
                    found_time,
                    job.source_platform,
                    job.company,
                    job.position,
                    job.link,
                    job.location,
                    job.work_type,
                    job.education_min,
                    job.salary_range or '',
                    round(job.match_score, 2),
                    deadline_str,
                    job.language,
                    'Baru',  # Initial status
                    '',      # Cover letter file path (empty initially)
                    '',      # CV tailored file path (empty initially)
                    job.notes or '',  # Notes field instead of ''
                    ''       # Keterangan (empty initially)
                ]]
                
                body = {'values': values}
                result = self.service.spreadsheets().values().append(
                    spreadsheetId=self.spreadsheet_id,
                    range='Lowongan!A:S',
                    valueInputOption='RAW',
                    insertDataOption='INSERT_ROWS',
                    body=body
                ).execute()
                updated_range = result.get('updates', {}).get('updatedRange', 'Lowongan')
                logger.info(f"Appended job '{job.position}' at '{job.company}' successfully to Sheets at {updated_range}.")
                # Add to local cache set to prevent subsequent duplicates in the same session
                self.existing_job_ids.add(job.job_id)
                self.existing_links.add(job.link.strip().lower())
                self.existing_comp_pos.add(f"{job.company.strip().lower()}|{job.position.strip().lower()}")
                self.append_count += 1
            return True
        except Exception as e:
            logger.error(f"Failed to append job to Google Sheets: {e}")
            return False

    def append_document(self, job_id: str, doc_type: str, file_path: str, model_used: str, duration_sec: int) -> bool:
        """Appends a record of a generated document to the 'Dokumen' sheet."""
        try:
            now_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            values = [[
                job_id,
                now_str,
                doc_type,
                file_path,
                model_used,
                duration_sec
            ]]
            
            body = {'values': values}
            result = self.service.spreadsheets().values().append(
                spreadsheetId=self.spreadsheet_id,
                range='Dokumen!A:F',
                valueInputOption='RAW',
                insertDataOption='INSERT_ROWS',
                body=body
            ).execute()
            updated_range = result.get('updates', {}).get('updatedRange', 'Dokumen')
            logger.info(f"Logged generated {doc_type} for job {job_id} in Sheets at {updated_range}.")
            return True
        except Exception as e:
            logger.error(f"Failed to append document record to Google Sheets: {e}")
            return False

    def _find_row_by_job_id(self, job_id: str) -> int:
        """Returns the 1-indexed row number where job_id is found in column A. Returns -1 if not found."""
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range='Lowongan!A:A'
            ).execute()
            rows = result.get('values', [])
            for index, row in enumerate(rows):
                if row and row[0] == job_id:
                    return index + 1  # 1-indexed row number
            return -1
        except Exception as e:
            logger.error(f"Failed to find row for job ID {job_id}: {e}")
            return -1

    def get_job_by_id(self, job_id: str) -> dict:
        """Fetches job details from the 'Lowongan' sheet for the given Job ID."""
        try:
            row_num = self._find_row_by_job_id(job_id)
            if row_num == -1:
                logger.error(f"Job ID {job_id} not found in spreadsheet.")
                return {}
            
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range=f'Lowongan!A{row_num}:S{row_num}'
            ).execute()
            
            values = result.get('values', [])
            if not values:
                return {}
            
            row = values[0]
            # Ensure row has exactly 19 elements to prevent IndexError
            while len(row) < 19:
                row.append('')
                
            return {
                'job_id': row[0],
                'date': row[1],
                'time': row[2],
                'source_platform': row[3],
                'company': row[4],
                'position': row[5],
                'link': row[6],
                'location': row[7],
                'work_type': row[8],
                'education_min': row[9],
                'salary_range': row[10],
                'match_score': float(str(row[11]).replace(',', '.')) if row[11] else 0.0,
                'deadline': row[12],
                'language': row[13],
                'status': row[14],
                'cover_letter_path': row[15],
                'cv_path': row[16],
                'notes': row[17],
                'keterangan': row[18]
            }
        except Exception as e:
            logger.error(f"Failed to fetch job by ID {job_id}: {e}")
            return {}

    def get_jobs(self, limit: int = 20, status: str = None, min_score: float = None) -> list[dict]:
        """Fetches job listings from spreadsheet, applying limit, status, and min_score filters."""
        try:
            result = self.service.spreadsheets().values().get(
                spreadsheetId=self.spreadsheet_id,
                range='Lowongan!A2:S'  # Skip header
            ).execute()
            
            rows = result.get('values', [])
            jobs = []
            
            for row in rows:
                if not row:
                    continue
                while len(row) < 19:
                    row.append('')
                    
                job = {
                    'job_id': row[0],
                    'date': row[1],
                    'time': row[2],
                    'source_platform': row[3],
                    'company': row[4],
                    'position': row[5],
                    'link': row[6],
                    'location': row[7],
                    'work_type': row[8],
                    'education_min': row[9],
                    'salary_range': row[10],
                    'match_score': float(str(row[11]).replace(',', '.')) if row[11] else 0.0,
                    'deadline': row[12],
                    'language': row[13],
                    'status': row[14],
                    'cover_letter_path': row[15],
                    'cv_path': row[16],
                    'notes': row[17],
                    'keterangan': row[18]
                }
                
                # Apply filters
                if status and job['status'].lower() != status.lower():
                    continue
                if min_score is not None and job['match_score'] < min_score:
                    continue
                    
                jobs.append(job)
                
            # Sort by date & time descending (latest first)
            jobs.sort(key=lambda x: (x['date'], x['time']), reverse=True)
            return jobs[:limit]
        except Exception as e:
            logger.error(f"Failed to fetch jobs list: {e}")
            return []

    def update_job_status(self, job_id: str, status: str = None, cover_letter_path: str = None, cv_path: str = None, notes: str = None, keterangan: str = None) -> bool:
        """Updates the status and optional document paths/notes/keterangan for a job by ID."""
        try:
            row_num = self._find_row_by_job_id(job_id)
            if row_num == -1:
                logger.error(f"Job ID {job_id} not found in spreadsheet for update.")
                return False
            
            # Prepare updates
            # Column O is column 15 (Status)
            # Column P is column 16 (Cover Letter Path)
            # Column Q is column 17 (CV Path)
            # Column R is column 18 (Notes)
            # Column S is column 19 (Keterangan)
            
            if status is not None:
                body_values = [[status]]
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'Lowongan!O{row_num}',
                    valueInputOption='RAW',
                    body={'values': body_values}
                ).execute()
            
            if cover_letter_path is not None:
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'Lowongan!P{row_num}',
                    valueInputOption='RAW',
                    body={'values': [[cover_letter_path]]}
                ).execute()
                
            if cv_path is not None:
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'Lowongan!Q{row_num}',
                    valueInputOption='RAW',
                    body={'values': [[cv_path]]}
                ).execute()
                
            if notes is not None:
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'Lowongan!R{row_num}',
                    valueInputOption='RAW',
                    body={'values': [[notes]]}
                ).execute()
                
            if keterangan is not None:
                self.service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=f'Lowongan!S{row_num}',
                    valueInputOption='RAW',
                    body={'values': [[keterangan]]}
                ).execute()
                
            logger.info(f"Successfully updated Job ID {job_id} in spreadsheet.")
            return True
        except Exception as e:
            logger.error(f"Failed to update job status in Google Sheets: {e}")
            return False
            
    def update_statistics(self, stats: dict) -> bool:
        """Updates statistics sheet (Sheet 3) with current overview metrics and breakdown."""
        try:
            # Clear range first to prevent trailing old data
            self.service.spreadsheets().values().clear(
                spreadsheetId=self.spreadsheet_id,
                range='Statistik!A1:B100'
            ).execute()

            # Set values for statistic dashboard
            values = [
                ["Metric", "Value"],
                ["Total Lowongan", stats.get("total_jobs", 0)],
                ["Baru", stats.get("status_baru", 0)],
                ["Dilamar", stats.get("status_dilamar", 0)],
                ["Proses", stats.get("status_proses", 0)],
                ["Ditolak", stats.get("status_ditolak", 0)],
                ["Rata-rata Match Score", f"{stats.get('avg_score', 0.0):.2f}"],
                ["Dokumen Dihasilkan", stats.get("total_docs", 0)],
                ["Terakhir Diupdate", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")]
            ]

            # Add Platform Breakdown
            breakdown = stats.get("platform_breakdown", {})
            if breakdown:
                values.append([])
                values.append(["Breakdown Per Platform", "Jumlah"])
                for platform, count in sorted(breakdown.items(), key=lambda x: x[1], reverse=True):
                    values.append([platform, count])

            self.service.spreadsheets().values().update(
                spreadsheetId=self.spreadsheet_id,
                range='Statistik!A1:B100',
                valueInputOption='RAW',
                body={'values': values}
            ).execute()
            logger.info("Spreadsheet statistics updated successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to update statistics sheet: {e}")
            return False
