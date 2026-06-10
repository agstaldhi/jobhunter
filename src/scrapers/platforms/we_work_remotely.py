import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger

class WeWorkRemotelyScraper(BaseScraper):
    RSS_URL = "https://weworkremotely.com/remote-jobs.rss"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from We Work Remotely's RSS feed."""
        logger.info("We Work Remotely: Fetching latest jobs from RSS feed...")
        
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(self.RSS_URL, headers=self.HEADERS)
            
            if response.status_code != 200:
                logger.error(f"We Work Remotely RSS returned status code: {response.status_code}")
                return []
                
            soup = BeautifulSoup(response.content, "xml")
            items = soup.find_all("item")
            
            listings = []
            logger.info(f"We Work Remotely: Processing {len(items)} items from RSS feed.")
            
            for item in items:
                try:
                    job = self.parse_listing(item)
                    if job:
                        # Perform keyword matching
                        if keywords:
                            match = False
                            for kw in keywords:
                                if kw.lower() in job.position.lower() or kw.lower() in job.job_description.lower():
                                    match = True
                                    break
                            if not match:
                                continue
                        if not self.should_keep_job(job.company, job.position, job.link, job.location, job.work_type, job.education_min):
                            continue
                        listings.append(job)
                except Exception as e:
                    logger.error(f"We Work Remotely: Error parsing RSS item: {e}")
                    continue
                    
            return listings

    def parse_listing(self, item) -> JobListing:
        """Parses an RSS <item> tag into a JobListing object."""
        raw_title = item.find("title").text if item.find("title") else "Unknown Job"
        link = item.find("link").text if item.find("link") else ""
        
        # We Work Remotely title format is usually "Company: Position" or "Company: Position (Region)"
        company = "Unknown Company"
        position = raw_title
        if ":" in raw_title:
            parts = raw_title.split(":", 1)
            company = parts[0].strip()
            position = parts[1].strip()
            
        raw_description = item.find("description").text if item.find("description") else ""
        if raw_description:
            # Clean HTML description
            desc_soup = BeautifulSoup(raw_description, "html.parser")
            job_description = desc_soup.get_text(separator="\n").strip()
        else:
            job_description = "No description provided."
            
        # Extract location if specified in the title, e.g., "Position (Anywhere)"
        location = "Remote"
        location_match = re.search(r"\((.*?)\)", position)
        if location_match:
            location = location_match.group(1).strip()
            # Remove location brackets from position name for clean format
            position = re.sub(r"\s*\(.*?\)\s*", "", position).strip()
            
        full_description = f"{position} at {company}\nLocation: {location}\n\nDescription:\n{job_description}"
        
        # Parse publication date
        pub_date_tag = item.find("pubDate")
        found_at = datetime.datetime.now()
        if pub_date_tag:
            try:
                # Format: Tue, 09 Jun 2026 07:15:00 +0000
                date_str = pub_date_tag.text.strip()
                # Parse RFC 2822 date
                found_at = datetime.datetime.strptime(date_str[:-6], "%a, %d %b %Y %H:%M:%S")
            except Exception as e:
                logger.debug(f"We Work Remotely: Failed to parse date string '{pub_date_tag.text}': {e}")
                
        # We Work Remotely is international English
        language = 'en'
        
        return JobListing(
            company=company,
            position=position,
            link=link,
            source_platform="We Work Remotely",
            location=location,
            work_type="remote",  # Always remote
            education_min="Not specified",
            job_description=full_description,
            language=language,
            found_at=found_at
        )

# Import re needed for regex
import re
