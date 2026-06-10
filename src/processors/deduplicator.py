import os
import json
import hashlib
from src.scrapers.base import JobListing
from src.utils.logger import logger

class Deduplicator:
    def __init__(self, cache_file: str = "data/seen_jobs.json"):
        self.cache_file = cache_file
        self.seen_hashes = self._load_cache()

    def _hash_job(self, job: JobListing) -> str:
        """Generates a short hash string based on company, position, and job link."""
        # Standardize strings to avoid minor difference duplicates
        company_clean = job.company.strip().lower()
        position_clean = job.position.strip().lower()
        link_clean = job.link.strip().lower()
        
        raw = f"{company_clean}|{position_clean}|{link_clean}"
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]

    def is_duplicate(self, job: JobListing) -> bool:
        """Checks if the job has been seen before by calculating and looking up its hash."""
        job_hash = self._hash_job(job)
        is_dup = job_hash in self.seen_hashes
        if is_dup:
            logger.debug(f"Deduplicator: Duplicate job detected: {job.position} at {job.company}")
        return is_dup

    def mark_seen(self, job: JobListing):
        """Marks the job as seen and saves the updated hash list to the cache file."""
        job_hash = self._hash_job(job)
        if job_hash not in self.seen_hashes:
            self.seen_hashes.add(job_hash)
            self._save_cache()

    def _load_cache(self) -> set:
        """Loads seen job hashes from the JSON cache file."""
        if not os.path.exists(self.cache_file):
            logger.debug("Deduplicator: No cache file found. Starting with empty history.")
            return set()
        
        try:
            with open(self.cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                logger.debug(f"Deduplicator: Loaded {len(data)} hashes from cache.")
                return set(data)
        except Exception as e:
            logger.error(f"Deduplicator: Failed to load seen jobs cache: {e}. Starting fresh.")
            return set()

    def _save_cache(self):
        """Saves current seen hashes set as a list into the JSON cache file."""
        try:
            # Create folder if it doesn't exist
            os.makedirs(os.path.dirname(self.cache_file), exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(list(self.seen_hashes), f, indent=4)
        except Exception as e:
            logger.error(f"Deduplicator: Failed to save seen jobs cache: {e}")
