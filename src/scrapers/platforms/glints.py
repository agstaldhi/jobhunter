import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class GlintsScraper(BaseScraper):
    BASE_URL = "https://glints.com"
    SEARCH_URL = "https://glints.com/id/opportunities/jobs/explore?keyword={keyword}"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Glints using Playwright to handle Javascript rendering."""
        listings = []
        
        logger.info("Glints: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            for keyword in keywords:
                url = self.SEARCH_URL.format(keyword=keyword)
                logger.info(f"Glints: Navigating to: {url}")
                
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    
                    # Wait for job card elements to render. 
                    # Glints uses containers matching href="/opportunities/jobs/..."
                    await page.wait_for_selector('a[href*="/opportunities/jobs/"]', timeout=15000)
                    
                    # Get the HTML content of the page
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    # Find job card containers
                    card_elems = soup.find_all(attrs={"data-glints-tracking-element-name": "job_card"})
                    if not card_elems:
                        # Fallback to general search results wrapper if the analytical attribute is not present
                        card_elems = soup.find_all(class_=lambda c: c and ('CompactJobCardWrapper' in c or 'JobcardContainer' in c))
                    
                    logger.info(f"Glints: Found {len(card_elems)} job cards for '{keyword}'.")
                    
                    # Parse each card
                    for card in card_elems:
                        try:
                            # 1. Find job link and title
                            link_elem = card.find("a", href=lambda h: h and "/opportunities/jobs/" in h)
                            if not link_elem:
                                continue
                                
                            relative_link = link_elem['href']
                            link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                            
                            # Extract Title
                            position = link_elem.get_text().strip()
                            if not position or position.lower() == "job opening":
                                # Fallback: try to find within heading elements
                                title_elem = card.find("h2") or card.find("h3") or card.find(class_=lambda c: c and 'title' in c.lower())
                                position = title_elem.get_text().strip() if title_elem else "Job Opening"
                            
                            # 2. Extract Company Name
                            company_elem = card.find(attrs={"data-cy": "company_name_job_card"}) or card.find(class_=lambda c: c and 'company' in c.lower())
                            company = company_elem.get_text().strip() if company_elem else "Unknown Company"
                            
                            # 3. Extract Location
                            location_elem = card.find(class_=lambda c: c and 'location' in c.lower())
                            location = location_elem.get_text().strip() if location_elem else "Indonesia"
                            
                            # Determine Work Type
                            card_text = card.get_text().lower()
                            work_type = "onsite"
                            if "remote" in card_text or "wfh" in card_text:
                                    work_type = "remote"
                            elif "hybrid" in card_text:
                                    work_type = "hybrid"
                                
                            # Determine Minimum Education
                            education_min = "Not specified"
                            if "sarjana" in card_text or "bachelor" in card_text or "s1" in card_text:
                                education_min = "S1"
                            elif "diploma" in card_text or "d3" in card_text or "d1" in card_text or "d4" in card_text:
                                education_min = "D3"
                            elif "sma" in card_text or "smk" in card_text or "high school" in card_text:
                                education_min = "SMA"
                                
                            if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                continue
                                
                            # Fetch Job Description
                            logger.info(f"Glints: Fetching job description for '{position}' at '{company}'...")
                            await self.rate_limiter.delay() # Wait between requests
                            
                            job_description = ""
                            async with httpx.AsyncClient(timeout=30) as client:
                                desc_resp = await client.get(link, headers=self.HEADERS)
                                if desc_resp.status_code == 200:
                                    desc_soup = BeautifulSoup(desc_resp.content, "html.parser")
                                    # Look for job description body
                                    desc_elem = desc_soup.find("div", class_=lambda c: c and 'JobDescription' in c) or desc_soup.find("main")
                                    if desc_elem:
                                        job_description = desc_elem.get_text(separator="\n").strip()
                                        
                            if not job_description:
                                job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nDetails at: {link}"
                                
                            # Detect language
                            language = 'id'
                            # Detect language robustly using stop-word frequency
                            language = detect_language(job_description)
                                
                            job = JobListing(
                                company=company,
                                position=position,
                                link=link,
                                source_platform="Glints",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now()
                            )
                            listings.append(job)
                            
                        except Exception as e:
                            logger.error(f"Glints: Error parsing job card: {e}")
                            continue
                            
                except Exception as e:
                    logger.error(f"Glints: Browser search navigation failed for keyword '{keyword}': {e}")
                    continue
                    
            await browser.close()
            
        return listings
