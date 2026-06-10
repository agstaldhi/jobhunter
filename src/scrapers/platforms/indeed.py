import datetime
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class IndeedScraper(BaseScraper):
    BASE_URL = "https://id.indeed.com"
    SEARCH_URL = "https://id.indeed.com/jobs?q={keyword}"

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Indeed Indonesia using Playwright."""
        listings = []
        
        logger.info("Indeed: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            for keyword in keywords:
                url = self.SEARCH_URL.format(keyword=keyword.replace(" ", "+"))
                logger.info(f"Indeed: Navigating to search URL: {url}")
                
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    
                    # Wait for job cards to render
                    try:
                        await page.wait_for_selector('.job_seen_beacon', timeout=15000)
                    except Exception:
                        logger.warning(f"Indeed: No job cards rendered for '{keyword}' within timeout.")
                        continue
                    
                    # Get page source and parse with BeautifulSoup
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    # Find all job cards
                    cards = soup.find_all(class_=lambda c: c and 'job_seen_beacon' in c)
                    logger.info(f"Indeed: Found {len(cards)} job cards for '{keyword}'.")
                    
                    for idx, card in enumerate(cards):
                        try:
                            # 1. Title and Link
                            title_elem = card.find("a", class_=lambda c: c and 'JobTitle' in c) or card.find("a", href=lambda h: h and ("/rc/clk" in h or "/viewjob" in h))
                            if not title_elem:
                                continue
                                
                            position = title_elem.get_text().strip()
                            relative_link = title_elem['href']
                            jk = title_elem.get("data-jk")
                            
                            if jk:
                                link = f"{self.BASE_URL}/viewjob?jk={jk}"
                            else:
                                link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                            
                            # 2. Company Name
                            company_elem = card.find(attrs={"data-testid": "company-name"}) or card.find(class_=lambda c: c and 'companyName' in c)
                            company = company_elem.get_text().strip() if company_elem else "Unknown Company"
                            
                            # 3. Location
                            location_elem = card.find(attrs={"data-testid": "text-location"}) or card.find(class_=lambda c: c and 'companyLocation' in c)
                            location = location_elem.get_text().strip() if location_elem else "Indonesia"
                            
                            # Determine Work Type
                            card_text = card.get_text().lower()
                            work_type = "onsite"
                            if "remote" in card_text or "wfh" in card_text or "dirumah" in card_text or "di rumah" in card_text:
                                work_type = "remote"
                            elif "hybrid" in card_text or "hibrida" in card_text:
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
                                
                            # Fetch description
                            job_description = ""
                            if jk:
                                logger.info(f"Indeed: Clicking card to load description for '{position}' at '{company}'...")
                                try:
                                    # Click the title in Playwright to open the details pane
                                    await page.locator(f'a[data-jk="{jk}"]').first.click(timeout=5000)
                                    await page.wait_for_timeout(1500) # Wait for pane content to load
                                    
                                    # Try to extract description from the side panel
                                    desc_locator = page.locator("#jobDescriptionText")
                                    if await desc_locator.count() > 0:
                                        job_description = await desc_locator.first.inner_text()
                                except Exception as click_err:
                                    logger.warning(f"Indeed: Could not retrieve description via click: {click_err}")
                            
                            # Fallback if description is still empty
                            if not job_description:
                                snippet_elem = card.find(class_=lambda c: c and ('snippet' in c.lower() or 'description' in c.lower()))
                                if snippet_elem:
                                    job_description = snippet_elem.get_text(separator="\n").strip()
                                else:
                                    job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nDetails at: {link}"
                            
                            # Clean up description
                            job_description = job_description.strip()
                            
                            # Detect language
                            language = 'id'
                            # Detect language robustly using stop-word frequency
                            language = detect_language(job_description)
                                
                            job = JobListing(
                                company=company,
                                position=position,
                                link=link,
                                source_platform="Indeed",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now()
                            )
                            listings.append(job)
                            
                            # Rate limit between card actions
                            await self.rate_limiter.delay()
                            
                        except Exception as card_err:
                            logger.error(f"Indeed: Error parsing job card index {idx}: {card_err}")
                            continue
                            
                except Exception as e:
                    logger.error(f"Indeed: Search failed for keyword '{keyword}': {e}")
                    continue
                    
            await browser.close()
            
        return listings
