import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger

class EternaIndonesiaScraper(BaseScraper):
    BASE_URL = "https://www.eternaindonesia.com"
    PORTAL_URL = "https://www.eternaindonesia.com/job-portal"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Eterna Indonesia using static HTTP requests."""
        listings = []
        
        logger.info(f"Eterna Indonesia: Fetching jobs from {self.PORTAL_URL}...")
        
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(self.PORTAL_URL, headers=self.HEADERS)
            
            if response.status_code != 200:
                logger.error(f"Eterna Indonesia: Portal returned status code {response.status_code}")
                return []
                
            soup = BeautifulSoup(response.content, "html.parser")
            
            # Find both featured hiring cards and regular job cards
            hiring_cards = soup.find_all(class_=lambda c: c and 'hiring-card' in c)
            grey_cards = soup.find_all(class_=lambda c: c and 'job-grey-card' in c)
            
            logger.info(f"Eterna Indonesia: Found {len(hiring_cards)} featured and {len(grey_cards)} regular job cards.")
            
            # Process Featured Cards
            for card in hiring_cards:
                try:
                    title_elem = card.find("h3", class_=lambda c: c and 'heading' in c.lower()) or card.find("h3")
                    if not title_elem:
                        continue
                    position = title_elem.get_text().strip()
                    
                    # Link
                    link_elem = card.find("a", class_=lambda c: c and 'button' in c.lower()) or card.find("a", href=True)
                    if not link_elem:
                        continue
                    relative_link = link_elem['href']
                    # Skip if it is a google form direct apply link (we need the job portal details page if possible, or keep it)
                    if "docs.google.com" in relative_link or "forms.gle" in relative_link:
                        # For featured cards, the link might be direct apply. Let's make it the portal URL
                        link = self.PORTAL_URL
                    else:
                        link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                    
                    company = "Eterna Indonesia Client"
                    location = "Remote"
                    work_type = "remote"
                    
                    # Tags
                    tags_div = card.find(class_=lambda c: c and 'categories' in c.lower())
                    if tags_div:
                        tag_texts = [t.get_text().strip() for t in tags_div.find_all(class_=lambda c: c and 'text' in c.lower())]
                        if tag_texts:
                            if any("onsite" in t.lower() or "on site" in t.lower() for t in tag_texts):
                                location = "On Site"
                                work_type = "onsite"
                            elif any("hybrid" in t.lower() for t in tag_texts):
                                location = "Hybrid"
                                work_type = "hybrid"
                                
                    job = await self.parse_and_filter_job(client, position, company, location, work_type, link, keywords)
                    if job:
                        listings.append(job)
                        
                except Exception as card_err:
                    logger.error(f"Eterna Indonesia: Error parsing featured card: {card_err}")
                    continue
                    
            # Process Regular Cards
            for card in grey_cards:
                try:
                    title_elem = card.find("h3", class_=lambda c: c and ('job-heading' in c.lower() or 'job-title' in c.lower())) or card.find("h3")
                    if not title_elem:
                        continue
                    position = title_elem.get_text().strip()
                    
                    # Link
                    link_elem = card.find("a", class_=lambda c: c and 'job-list' in c.lower()) or card.find("a", href=True)
                    if not link_elem:
                        continue
                    relative_link = link_elem['href']
                    link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                    
                    # Company
                    client_elem = card.find("p", class_=lambda c: c and 'paragraph' in c.lower())
                    company = client_elem.get_text().strip() if client_elem else "U.S. Based Client"
                    company = f"Eterna Client ({company})"
                    
                    location = "Remote"
                    work_type = "remote"
                    
                    # Tags
                    tag_elems = card.find_all(class_=lambda c: c and 'tags' in c.lower())
                    tag_texts = [t.get_text().strip().lower() for t in tag_elems]
                    if tag_texts:
                        if any("on site" in t or "onsite" in t for t in tag_texts):
                            location = "On Site"
                            work_type = "onsite"
                        elif any("hybrid" in t for t in tag_texts):
                            location = "Hybrid"
                            work_type = "hybrid"
                            
                    job = await self.parse_and_filter_job(client, position, company, location, work_type, link, keywords)
                    if job:
                        listings.append(job)
                        
                except Exception as card_err:
                    logger.error(f"Eterna Indonesia: Error parsing regular card: {card_err}")
                    continue
                    
            return listings

    async def parse_and_filter_job(self, client: httpx.AsyncClient, position: str, company: str, location: str, work_type: str, link: str, keywords: List[str]) -> JobListing:
        """Helper to fetch descriptions, filter by keyword, and create a JobListing."""
        # Pre-filter check to avoid redundant HTTP requests
        if not self.should_keep_job(company, position, link, location, work_type, education_min="Not specified"):
            return None

        # Check title match first to save requests
        title_match = False
        if keywords:
            for kw in keywords:
                if kw.lower() in position.lower():
                    title_match = True
                    break
        else:
            title_match = True
            
        # If title doesn't match and we have keywords, we still check the description
        # Fetch Job Description
        job_description = ""
        if link != self.PORTAL_URL:
            logger.info(f"Eterna Indonesia: Fetching job details from {link}...")
            await self.rate_limiter.delay()
            try:
                desc_resp = await client.get(link, headers=self.HEADERS)
                if desc_resp.status_code == 200:
                    desc_soup = BeautifulSoup(desc_resp.content, "html.parser")
                    desc_elem = desc_soup.find(class_=lambda c: c and 'richtext' in c.lower()) or desc_soup.find(class_=lambda c: c and 'subheading-dark-2' in c.lower())
                    if desc_elem:
                        job_description = desc_elem.get_text(separator="\n").strip()
            except Exception as desc_err:
                logger.warning(f"Eterna Indonesia: Failed to fetch description from {link}: {desc_err}")
                
        if not job_description:
            job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nFull details at: {link}"
            
        # Clean description
        job_description = job_description.strip()
        
        # Verify match against keywords (title or description)
        if keywords and not title_match:
            match = False
            for kw in keywords:
                if kw.lower() in job_description.lower():
                    match = True
                    break
            if not match:
                # Skip job as it doesn't match keywords
                return None
                
        # Detect language
        language = 'en'
        id_keywords = ["kualifikasi", "persyaratan", "tanggung jawab", "deskripsi", "pekerjaan"]
        if any(w in job_description.lower() for w in id_keywords):
            language = 'id'
            
        # Determine Education
        education_min = "Not specified"
        desc_lower = job_description.lower()
        if "sarjana" in desc_lower or "bachelor" in desc_lower or "s1" in desc_lower:
            education_min = "S1"
        elif "diploma" in desc_lower or "d3" in desc_lower:
            education_min = "D3"
        elif "sma" in desc_lower or "smk" in desc_lower:
            education_min = "SMA"
            
        return JobListing(
            company=company,
            position=position,
            link=link,
            source_platform="Eterna Indonesia",
            location=location,
            work_type=work_type,
            education_min=education_min,
            job_description=job_description,
            language=language,
            found_at=datetime.datetime.now()
        )
