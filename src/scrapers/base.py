import datetime
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List
from src.utils.rate_limiter import RateLimiter
from src.utils.logger import logger

@dataclass
class JobListing:
    """Standardized job data structure representing a job vacancy."""
    company: str
    position: str
    link: str
    source_platform: str
    location: str
    work_type: str                         # onsite | remote | hybrid
    education_min: str                     # SMA | D3 | S1 | S2 | Not specified
    job_description: str                   # Full description for LLM scoring and cover letter matching
    language: str                          # id | en
    salary_range: Optional[str] = None
    deadline: Optional[str] = None          # String format or None
    found_at: datetime.datetime = field(default_factory=datetime.datetime.now)
    job_id: str = ""
    match_score: float = 0.0
    notes: str = ""

class BaseScraper(ABC):
    """Abstract Base Class for all JobHunter Scrapers."""
    
    def __init__(self, config: dict):
        self.config = config
        # Default rate limiter
        self.rate_limiter = RateLimiter(min_delay=2, max_delay=5)

    @abstractmethod
    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes job listings based on the list of keywords. Must be implemented by subclasses."""
        pass

    async def safe_scrape(self, keywords: List[str]) -> List[JobListing]:
        """Wrapper around scrape with retry logic and error handling."""
        scraper_name = self.__class__.__name__
        logger.info(f"Starting scraping on {scraper_name}...")
        for attempt in range(3):
            try:
                results = await self.scrape(keywords)
                logger.info(f"{scraper_name} successfully scraped {len(results)} raw jobs (Attempt {attempt+1}).")
                
                # Post-process results to automatically infer missing fields (deadline, salary_range)
                for job in results:
                    if not job.deadline and job.job_description:
                        job.deadline = self._infer_deadline(job.job_description)
                    if not job.salary_range and job.job_description:
                        job.salary_range = self._infer_salary(job.job_description)
                
                return results
            except Exception as e:
                logger.error(f"{scraper_name} failed (Attempt {attempt+1}/3) with error: {e}")
                if attempt < 2:
                    await self.rate_limiter.delay()
                else:
                    logger.critical(f"{scraper_name} execution aborted after 3 failed attempts.")
                    return []
        return []

    def _infer_deadline(self, text: str) -> Optional[str]:
        if not text:
            return None
        
        text_lower = text.lower()
        keywords = [
            "apply before", "deadline", "tenggat", "paling lambat",
            "close date", "sampai tanggal", "kirim sebelum", "sebelum tanggal",
            "expired", "expiry", "due date"
        ]
        
        for kw in keywords:
            idx = text_lower.find(kw)
            if idx == -1:
                continue
                
            # Get a window of 60 characters after the keyword
            window = text[idx + len(kw):idx + len(kw) + 60].strip()
            
            # 1. Look for YYYY-MM-DD
            match_ymd = re.search(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b", window)
            if match_ymd:
                return match_ymd.group(0)
                
            # 2. Look for DD-MM-YYYY or DD/MM/YYYY
            match_dmy = re.search(r"\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b", window)
            if match_dmy:
                return match_dmy.group(0)
                
            # 3. Look for DD Month YYYY or Month DD, YYYY
            months_regex = (
                r"(?:january|february|march|april|may|june|july|august|september|october|november|december|"
                r"jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec|"
                r"januari|februari|maret|mei|juni|juli|agustus|september|oktober|desember|"
                r"des|okt|agt)"
            )
            
            match_wordy1 = re.search(rf"\b\d{{1,2}}\s+{months_regex}\s+\d{{4}}\b", window, re.IGNORECASE)
            if match_wordy1:
                return match_wordy1.group(0)
                
            match_wordy2 = re.search(rf"\b{months_regex}\s+\d{{1,2}}(?:,)?\s+\d{{4}}\b", window, re.IGNORECASE)
            if match_wordy2:
                return match_wordy2.group(0)
                
        return None

    def _infer_salary(self, text: str) -> Optional[str]:
        if not text:
            return None
        
        # 1. IDR / Rp format (e.g., Rp 5.000.000 - 8.000.000 or IDR 10,000,000)
        rp_pattern = r"(?:rp\.?|idr)\s?\d{1,3}(?:[\.,]\d{3})*(?:\s?(?:-|s/d|to)\s?(?:rp\.?|idr)?\s?\d{1,3}(?:[\.,]\d{3})*)?"
        match_rp = re.search(rp_pattern, text, re.IGNORECASE)
        if match_rp:
            return re.sub(r"\s+", " ", match_rp.group(0)).strip()
            
        # 2. Short Indonesian format (e.g., 5jt - 8jt)
        jt_pattern = r"\b\d{1,2}(?:\.\d)?\s?jt\b(?:\s?-\s?\d{1,2}(?:\.\d)?\s?jt\b)?"
        match_jt = re.search(jt_pattern, text, re.IGNORECASE)
        if match_jt:
            return match_jt.group(0).strip()
            
        # 3. USD / Dollar format (e.g., $3,000 - $5,000 or USD 4000)
        usd_pattern = r"(?:\$|usd)\s?\d{1,3}(?:,\d{3})*(?:\s?(?:-|to)\s?(?:\$|usd)?\s?\d{1,3}(?:,\d{3})*)?"
        match_usd = re.search(usd_pattern, text, re.IGNORECASE)
        if match_usd:
            return re.sub(r"\s+", " ", match_usd.group(0)).strip()
            
        # 4. K-notation (e.g., 50k - 70k or $5k - $8k)
        k_pattern = r"(?:\$|usd)?\s?\d{1,3}\s?k\b(?:\s?-\s?(?:\$|usd)?\s?\d{1,3}\s?k\b)?"
        match_k = re.search(k_pattern, text, re.IGNORECASE)
        if match_k:
            return match_k.group(0).strip()
            
        return None

    def should_keep_job(
        self,
        company: str,
        position: str,
        link: str,
        location: str,
        work_type: str = "onsite",
        education_min: str = "Not specified"
    ) -> bool:
        """Determines if a job should be kept based on pre-filter rules before fetching details."""
        if hasattr(self, 'pre_filter'):
            # Create a dummy JobListing to pass to pre_filter
            from src.scrapers.base import JobListing
            dummy = JobListing(
                company=company,
                position=position,
                link=link,
                source_platform=self.__class__.__name__,
                location=location,
                work_type=work_type,
                education_min=education_min,
                job_description="",
                language="id"
            )
            return self.pre_filter(dummy)
        return True
