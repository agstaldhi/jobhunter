import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger

class RemoteOkScraper(BaseScraper):
    API_URL = "https://remoteok.com/api"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Remote OK public JSON API and filters them by keywords."""
        logger.info("Remote OK: Fetching latest job postings from API...")
        
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(self.API_URL, headers=self.HEADERS)
            
            if response.status_code != 200:
                logger.error(f"Remote OK API returned status code: {response.status_code}")
                return []
                
            data = response.json()
            
            # The first item in the Remote OK JSON array is a legal disclaimer/info, skip it
            if not isinstance(data, list) or len(data) <= 1:
                logger.warning("Remote OK API returned empty or invalid data format.")
                return []
                
            raw_jobs = data[1:]
            listings = []
            
            logger.info(f"Remote OK: Processing {len(raw_jobs)} total listings from API.")
            
            for item in raw_jobs:
                try:
                    job = self.parse_listing(item)
                    if job:
                        # Perform keyword matching on the raw scraper level if keywords are defined
                        if keywords:
                            match = False
                            for kw in keywords:
                                if kw.lower() in job.position.lower() or kw.lower() in job.job_description.lower():
                                    match = True
                                    break
                            if not match:
                                continue  # Skip if no keywords match at this level
                        if not self.should_keep_job(job.company, job.position, job.link, job.location, job.work_type, job.education_min):
                            continue
                        listings.append(job)
                except Exception as e:
                    logger.error(f"Remote OK: Error parsing job item: {e}")
                    continue
                    
            return listings

    def parse_listing(self, item: dict) -> JobListing:
        """Parses a raw Remote OK JSON item into a JobListing object."""
        company = item.get('company', 'Unknown')
        position = item.get('position', 'Job Opening')
        link = item.get('url', '')
        
        # Clean HTML tags from the description to get clean plain text
        raw_description = item.get('description', '')
        if raw_description:
            soup = BeautifulSoup(raw_description, "lxml")
            job_description = soup.get_text(separator="\n").strip()
        else:
            job_description = "No description provided."
            
        location = item.get('location', 'Remote')
        salary_range = item.get('salary', '')
        
        # Format tags
        tags = item.get('tags', [])
        tags_str = f"Tags: {', '.join(tags)}" if tags else ""
        full_description = f"{position} at {company}\nLocation: {location}\nSalary: {salary_range}\n\n{tags_str}\n\nDescription:\n{job_description}"
        
        # Date parsing
        epoch = item.get('date', None)
        found_at = datetime.datetime.now()
        if epoch:
            try:
                # remote ok dates are often ISO strings instead of numeric epochs now
                if isinstance(epoch, str):
                    # parse e.g. "2026-06-08T12:00:00Z"
                    cleaned_date = epoch.replace("Z", "+00:00")
                    found_at = datetime.datetime.fromisoformat(cleaned_date)
                else:
                    found_at = datetime.datetime.fromtimestamp(int(epoch))
            except Exception as e:
                logger.debug(f"Remote OK: Failed to parse date '{epoch}': {e}. Using current time.")

        # Determine language (Remote OK is almost exclusively English)
        language = 'en'
        
        # Return listing
        return JobListing(
            company=company,
            position=position,
            link=link,
            source_platform="Remote OK",
            location=location,
            work_type="remote",  # Always remote on Remote OK
            education_min="Not specified",  # Not provided in API
            salary_range=salary_range,
            job_description=full_description,
            language=language,
            found_at=found_at
        )
