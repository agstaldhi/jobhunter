import datetime
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger

class FiverrScraper(BaseScraper):
    BASE_URL = "https://www.fiverr.com"
    SEARCH_URL = "https://www.fiverr.com/search/gigs?query={keyword}"

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes gigs from Fiverr matching the provided keywords using Playwright."""
        listings = []
        
        logger.info("Fiverr: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            for keyword in keywords:
                url = self.SEARCH_URL.format(keyword=keyword.replace(" ", "%20"))
                logger.info(f"Fiverr: Navigating to search URL: {url}")
                
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2000)
                    
                    # Wait for gig cards to render
                    try:
                        await page.wait_for_selector('[class*="gig-card-layout"]', timeout=15000)
                    except Exception:
                        # Fallback wait
                        await page.wait_for_timeout(3000)
                        
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    # Find all gig cards
                    cards = soup.find_all(class_=lambda c: c and ('gig-card-layout' in c or 'gig-wrapper' in c))
                    if not cards:
                        cards = soup.find_all(attrs={"data-gigs-item": "true"})
                    if not cards:
                        # Fallback: find divs containing elements that look like gig links
                        cards = soup.find_all("div", class_=lambda c: c and 'card' in c.lower())
                        
                    logger.info(f"Fiverr: Found {len(cards)} gig cards for '{keyword}'.")
                    
                    for idx, card in enumerate(cards):
                        try:
                            # 1. Gig Link and Title
                            # Fiverr titles are usually inside a div or h3, and have a link
                            title_elem = card.find(class_=lambda c: c and 'gig-title' in c.lower()) or card.find("h3")
                            title_link = None
                            if title_elem:
                                title_link = title_elem.find("a") or title_elem
                            if not title_link:
                                title_link = card.find("a", href=lambda h: h and "/gigs/" in h) or card.find("a", href=True)
                                
                            if not title_link or not title_link.get("href"):
                                continue
                                
                            position = title_link.get_text().strip()
                            if not position or len(position) < 5:
                                # Fallback if text is empty
                                continue
                                
                            relative_link = title_link['href']
                            # Exclude account pages, sign-in, etc.
                            if any(x in relative_link for x in ["/login", "/join", "/categories", "/terms", "/privacy"]):
                                continue
                                
                            link = self.BASE_URL + relative_link if relative_link.startswith("/") else relative_link
                            
                            # 2. Seller Name (as Company)
                            seller_elem = card.find(class_=lambda c: c and ('seller-name' in c.lower() or 'seller-info' in c.lower()))
                            seller_name = "Unknown Seller"
                            if seller_elem:
                                seller_name = seller_elem.get_text().strip()
                            else:
                                # Try to extract from URL if format is fiverr.com/username/gig-slug
                                path_parts = relative_link.strip("/").split("/")
                                if len(path_parts) > 0:
                                    seller_name = path_parts[0]
                                    
                            company = f"Fiverr Freelancer ({seller_name})"
                            
                            # Fiverr is freelance remote
                            work_type = "freelance"
                            location = "Remote / Worldwide"
                            education_min = "Not specified"
                            
                            # 3. Price and description
                            price_elem = card.find(class_=lambda c: c and 'price' in c.lower())
                            price_text = price_elem.get_text().strip() if price_elem else ""
                            
                            job_description = f"Fiverr Gig: {position}\nSeller: {seller_name}\nPrice: {price_text}\nWork Type: Freelance Remote\nGig details at: {link}"
                            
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
                                source_platform="Fiverr",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now()
                            )
                            listings.append(job)
                            
                        except Exception as card_err:
                            logger.error(f"Fiverr: Error parsing card index {idx}: {card_err}")
                            continue
                            
                except Exception as e:
                    logger.error(f"Fiverr: Search failed for keyword '{keyword}': {e}")
                    continue
                    
            await browser.close()
            
        return listings
