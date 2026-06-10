import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class JobStreetScraper(BaseScraper):
    BASE_URL = "https://id.jobstreet.com"
    SEARCH_URL = "https://id.jobstreet.com/id/{keyword}-jobs"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from JobStreet Indonesia using Playwright."""
        listings = []
        
        logger.info("JobStreet: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                for keyword in keywords:
                    # Format keyword (e.g. "Web Developer" -> "web-developer")
                    formatted_kw = "-".join(keyword.lower().strip().split())
                    url = self.SEARCH_URL.format(keyword=formatted_kw)
                    logger.info(f"JobStreet: Navigating to search URL: {url}")
                    
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        
                        # Wait for job card elements to render
                        try:
                            await page.wait_for_selector('[data-automation^="jobCard"]', timeout=15000)
                        except Exception:
                            logger.warning(f"JobStreet: No job cards rendered for '{keyword}' within timeout.")
                            continue
                            
                        html = await page.content()
                        soup = BeautifulSoup(html, "html.parser")
                        
                        # Find job cards using the SEEK stable data-automation attributes
                        cards = soup.find_all(attrs={"data-automation": lambda a: a and a.startswith("jobCard")})
                        if not cards:
                            # Fallback to general articles
                            cards = soup.find_all("article")
                            
                        logger.info(f"JobStreet: Found {len(cards)} job cards for '{keyword}'.")
                        
                        for card in cards:
                            try:
                                # 1. Title and Link
                                title_elem = card.find("a", attrs={"data-automation": "jobTitle"})
                                if not title_elem:
                                    continue
                                    
                                position = title_elem.get_text().strip()
                                relative_link = title_elem['href']
                                link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                                
                                # 2. Company Name
                                company_elem = card.find(attrs={"data-automation": "jobCompany"})
                                company = company_elem.get_text().strip() if company_elem else "Unknown Company"
                                
                                # 3. Location
                                location_elem = card.find(attrs={"data-automation": "jobLocation"})
                                location = location_elem.get_text().strip() if location_elem else "Indonesia"
                                
                                # Determine Work Type
                                card_text = card.get_text().lower()
                                work_type = "onsite"
                                if "remote" in card_text or "wfh" in card_text or "dirumah" in card_text or "di rumah" in card_text:
                                    work_type = "remote"
                                elif "hybrid" in card_text:
                                    work_type = "hybrid"
                                    
                                # Determine Min Education
                                education_min = "Not specified"
                                if "sarjana" in card_text or "bachelor" in card_text or "s1" in card_text or "s2" in card_text:
                                    education_min = "S1"
                                elif "diploma" in card_text or "d3" in card_text or "d1" in card_text or "d4" in card_text:
                                    education_min = "D3"
                                elif "sma" in card_text or "smk" in card_text or "high school" in card_text:
                                    education_min = "SMA"
                                    
                                if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                    continue
                                    
                                # Fetch full job description
                                logger.info(f"JobStreet: Fetching job description for '{position}' at '{company}'...")
                                await self.rate_limiter.delay() # Wait between requests
                                
                                job_description = ""
                                try:
                                    desc_resp = await client.get(link, headers=self.HEADERS)
                                    if desc_resp.status_code == 200:
                                        desc_soup = BeautifulSoup(desc_resp.content, "html.parser")
                                        # Look for SEEK's job description tag
                                        desc_elem = desc_soup.find(attrs={"data-automation": "jobDescription"}) or desc_soup.find(class_=lambda c: c and 'job-details' in c.lower())
                                        if desc_elem:
                                            job_description = desc_elem.get_text(separator="\n").strip()
                                except Exception as desc_err:
                                    logger.warning(f"JobStreet: Failed to fetch detail page: {desc_err}")
                                    
                                # Fallback to card short description snippet if full page fetch fails
                                if not job_description:
                                    snippet_elem = card.find(attrs={"data-automation": "jobShortDescription"})
                                    if snippet_elem:
                                        job_description = snippet_elem.get_text(separator="\n").strip()
                                    else:
                                        job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nDetails at: {link}"
                                
                                # Detect language
                                language = 'id'
                                # Detect language robustly using stop-word frequency
                                language = detect_language(job_description)
                                    
                                job = JobListing(
                                    company=company,
                                    position=position,
                                    link=link,
                                    source_platform="JobStreet",
                                    location=location,
                                    work_type=work_type,
                                    education_min=education_min,
                                    job_description=job_description,
                                    language=language,
                                    found_at=datetime.datetime.now()
                                )
                                listings.append(job)
                                
                            except Exception as card_err:
                                logger.error(f"JobStreet: Error parsing card: {card_err}")
                                continue
                                
                    except Exception as e:
                        logger.error(f"JobStreet: Navigation failed for keyword '{keyword}': {e}")
                        continue
                        
            await browser.close()
            
        return listings
