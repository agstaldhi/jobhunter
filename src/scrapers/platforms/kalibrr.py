import asyncio
import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class KalibrrScraper(BaseScraper):
    BASE_URL = "https://www.kalibrr.com"
    SEARCH_URL = "https://www.kalibrr.com/id-ID/home/te/{keyword}"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Kalibrr matching the provided keywords using Playwright."""
        listings = []
        
        logger.info("Kalibrr: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                for idx, keyword in enumerate(keywords):
                    if idx > 0:
                        # Sleep between keyword searches to prevent rate limiting
                        await self.rate_limiter.delay()
                        
                    # Standardize keyword for URL (e.g. "Frontend Developer" -> "Frontend-Developer")
                    formatted_kw = keyword.replace(" ", "-")
                    url = self.SEARCH_URL.format(keyword=formatted_kw)
                    logger.info(f"Kalibrr: Navigating to search URL: {url}")
                    
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        
                        # Wait for the schema itemprop="name" title link to appear
                        await page.wait_for_selector('a[itemprop="name"]', timeout=15000)
                        
                        html = await page.content()
                        soup = BeautifulSoup(html, "html.parser")
                        
                        # Find all job title links
                        job_links = soup.find_all("a", itemprop="name")
                        logger.info(f"Kalibrr: Found {len(job_links)} job listings for '{keyword}'.")
                        
                        for link_elem in job_links:
                            try:
                                relative_link = link_elem['href']
                                # Avoid matching company profile links that might have itemprop="name" (though usually they don't)
                                if "/jobs/" not in relative_link:
                                    continue
                                    
                                link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                                position = link_elem.get_text().strip()
                                
                                # Skip junk/control titles
                                if len(position) < 5:
                                    logger.debug(f"Kalibrr: Skipping job '{position}' (length < 5)")
                                    continue
                                if any(blacklist_term in position.lower() for blacklist_term in ["view post", "apply", "detail", "selengkapnya", "lihat lowongan"]):
                                    logger.debug(f"Kalibrr: Skipping job '{position}' (blacklisted title term)")
                                    continue
                                
                                # Traverse up to find the card container
                                card = link_elem.find_parent("div", class_=lambda c: c and ('css-1otdiuc' in c or 'k-font-dm-sans' in c))
                                if not card:
                                    # Fallback: climb up to find an ancestor div containing the company link /c/
                                    for parent in link_elem.parents:
                                        if parent.name == "div" and parent.find("a", href=lambda h: h and "/c/" in h):
                                            card = parent
                                            break
                                if not card:
                                    card = link_elem.parent.parent.parent.parent
                                
                                # Extract Company Name
                                company = "Unknown Company"
                                if card:
                                    company_elem = card.select_one('span[data-cy="company_name"]')
                                    if not company_elem:
                                        company_elem = card.select_one('a[href*="/c/"]')
                                        if company_elem and company_elem.get('href') == link_elem.get('href'):
                                            company_elem = None
                                            
                                    if not company_elem:
                                        # Fallback to search list of a elements
                                        for a_elem in card.find_all("a", href=lambda h: h and "/c/" in h):
                                            if a_elem.get('href') == link_elem.get('href'):
                                                continue
                                            text_val = a_elem.get_text().strip()
                                            if text_val:
                                                company_elem = a_elem
                                                break
                                    if not company_elem:
                                        for a_elem in card.find_all("a", class_=lambda c: c and 'k-text-subdued' in c):
                                            if a_elem.get('href') == link_elem.get('href'):
                                                continue
                                            text_val = a_elem.get_text().strip()
                                            if text_val:
                                                company_elem = a_elem
                                                break
                                    if company_elem:
                                        company = company_elem.get_text().strip()
                                
                                # Extract Location and Salary from card
                                location = "Indonesia"
                                salary_range = ""
                                if card:
                                    gray_elems = card.find_all(class_=lambda c: c and 'k-text-gray-500' in c)
                                    for elem in gray_elems:
                                        txt = elem.get_text().strip()
                                        if not txt:
                                            continue
                                        # Detect location
                                        if any(loc in txt.lower() for loc in ["jakarta", "surabaya", "malang", "kediri", "indonesia", "bandung", "yogyakarta", "sleman", "tangerang", "bekasi"]):
                                            location = txt
                                        # Detect salary
                                        elif any(sal in txt.lower() for sal in ["gaji", "tidak diumumkan", "idr", "rp"]):
                                            salary_range = txt
                                
                                # Determine Work Type and Education Min from card text
                                work_type = "onsite"
                                education_min = "Not specified"
                                if card:
                                    card_text = card.get_text().lower()
                                    if "remote" in card_text or "work from home" in card_text or "wfh" in card_text:
                                        work_type = "remote"
                                    elif "hybrid" in card_text:
                                        work_type = "hybrid"
                                        
                                    if "sarjana" in card_text or "bachelor" in card_text or "s1" in card_text:
                                        education_min = "S1"
                                    elif "diploma" in card_text or "d3" in card_text or "d1" in card_text or "d4" in card_text:
                                        education_min = "D3"
                                    elif "sma" in card_text or "smk" in card_text or "high school" in card_text:
                                        education_min = "SMA"
                                
                                if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                    continue

                                # Fetch full job description from job details page
                                logger.info(f"Kalibrr: Fetching job description for '{position}' at '{company}'...")
                                await self.rate_limiter.delay() # Respect rate limits
                                desc_response = await client.get(link, headers=self.HEADERS)
                                
                                job_description = ""
                                if desc_response.status_code == 200:
                                    desc_soup = BeautifulSoup(desc_response.content, "html.parser")
                                    desc_elem = desc_soup.find("div", itemprop="description") or desc_soup.find("div", class_=lambda c: c and 'description' in c.lower())
                                    if desc_elem:
                                        job_description = desc_elem.get_text(separator="\n").strip()
                                    else:
                                        main_content = desc_soup.find("main") or desc_soup.find("article")
                                        if main_content:
                                            job_description = main_content.get_text(separator="\n").strip()
                                            
                                if not job_description:
                                    job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nFull details at: {link}"
                                    
                                # Detect language
                                language = 'id'
                                # Detect language robustly using stop-word frequency
                                language = detect_language(job_description)
                                    
                                # Create JobListing
                                job = JobListing(
                                    company=company,
                                    position=position,
                                    link=link,
                                    source_platform="Kalibrr",
                                    location=location,
                                    work_type=work_type,
                                    education_min=education_min,
                                    job_description=job_description,
                                    language=language,
                                    salary_range=salary_range,
                                    found_at=datetime.datetime.now()
                                )
                                listings.append(job)
                                
                            except Exception as e:
                                logger.error(f"Kalibrr: Error parsing job card: {e}")
                                continue
                                
                    except Exception as e:
                        logger.error(f"Kalibrr: Browser search navigation failed for keyword '{keyword}': {e}")
                        # Sleep longer (10-15s) after a timeout/error before the next keyword
                        import random
                        timeout_delay = random.uniform(10.0, 15.0)
                        logger.info(f"Kalibrr: Sleeping for {timeout_delay:.2f} seconds after navigation failure...")
                        await asyncio.sleep(timeout_delay)
                        continue
                        
            await browser.close()
            
        return listings
