import datetime
import re
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class UpworkScraper(BaseScraper):
    BASE_URL = "https://www.upwork.com"
    SEARCH_URL = "https://www.upwork.com/nx/search/jobs/?nbs=1&q={keyword}"

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Upwork using Playwright."""
        listings = []
        
        logger.info("Upwork: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            for keyword in keywords:
                url = self.SEARCH_URL.format(keyword=keyword.replace(" ", "%20"))
                logger.info(f"Upwork: Navigating to search URL: {url}")
                
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2000)
                    
                    # Wait for articles to render
                    try:
                        await page.wait_for_selector('article', timeout=15000)
                    except Exception:
                        logger.warning(f"Upwork: No job articles rendered for '{keyword}' within timeout.")
                        continue
                        
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    # Find all article cards
                    cards = soup.find_all("article")
                    logger.info(f"Upwork: Found {len(cards)} job cards for '{keyword}'.")
                    
                    for idx, card in enumerate(cards):
                        try:
                            # 1. Find Title and Link
                            title_link = card.find("a", href=lambda h: h and "/jobs/" in h)
                            if not title_link:
                                continue
                                
                            position = title_link.get_text().strip()
                            relative_link = title_link['href']
                            link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                            
                            # 2. Extract Client Location (as Location) and Company
                            card_text = card.get_text()
                            location = "Remote / Worldwide"
                            
                            # Search for client location in text (e.g. "Client: United States" or "United States")
                            # Upwork usually has a small metadata section at the bottom, e.g. "Payment verified", "United States", etc.
                            # We can find elements with data-test="client-country" or search text.
                            country_elem = card.find(attrs={"data-test": "client-country"})
                            if country_elem:
                                location = country_elem.get_text().strip()
                            else:
                                # Fallback regex search for common countries
                                for country in ["United States", "United Kingdom", "Canada", "Australia", "Germany", "France", "Indonesia", "Singapore"]:
                                    if country.lower() in card_text.lower():
                                        location = f"Remote ({country})"
                                        break
                                        
                            company = f"Upwork Client ({location})"
                            work_type = "remote"
                            education_min = "Not specified"
                            
                            # 3. Extract Job Description snippet from the card
                            # Upwork lists description snippets inside span[data-test="job-description-text"]
                            desc_elem = card.find(attrs={"data-test": "job-description-text"}) or card.find(class_=lambda c: c and 'job-description' in c.lower())
                            if desc_elem:
                                job_description = desc_elem.get_text(separator="\n").strip()
                            else:
                                # Fallback to card text paragraph
                                p_elems = card.find_all("p")
                                job_description = ""
                                for p_tag in p_elems:
                                    p_text = p_tag.get_text().strip()
                                    if len(p_text) > 100:
                                        job_description = p_text
                                        break
                                        
                            if not job_description:
                                job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nFull details at: {link}"
                                
                            # Clean up description
                            job_description = job_description.strip()
                            
                            # Detect language
                            language = 'en'
                            # Detect language robustly using stop-word frequency
                            language = detect_language(job_description)
                                
                            if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                continue

                            job = JobListing(
                                company=company,
                                position=position,
                                link=link,
                                source_platform="Upwork",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now()
                            )
                            listings.append(job)
                            
                        except Exception as card_err:
                            logger.error(f"Upwork: Error parsing job card index {idx}: {card_err}")
                            continue
                            
                except Exception as e:
                    logger.error(f"Upwork: Search failed for keyword '{keyword}': {e}")
                    continue
                    
            await browser.close()
            
        return listings
