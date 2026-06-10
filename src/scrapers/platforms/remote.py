import datetime
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger

class RemoteScraper(BaseScraper):
    BASE_URL = "https://remote.com"
    SEARCH_URL = "https://remote.com/jobs/all?query={keyword}"

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Remote.com using Playwright."""
        listings = []
        
        logger.info("Remote.com: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            
            page = await context.new_page()
            
            for keyword in keywords:
                url = self.SEARCH_URL.format(keyword=keyword.replace(" ", "+"))
                logger.info(f"Remote.com: Navigating to search URL: {url}")
                
                try:
                    await page.goto(url, wait_until="networkidle", timeout=60000)
                    await page.wait_for_timeout(2000) # Give it extra time to render lists
                    
                    # Wait for job links to render on the page
                    try:
                        await page.wait_for_selector('a[href*="/jobs/"]', timeout=15000)
                    except Exception:
                        logger.warning(f"Remote.com: No job links rendered for '{keyword}' within timeout.")
                        continue
                        
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    # Find all <a> tags containing "/jobs/" but not navigation/system urls
                    all_links = soup.find_all("a", href=True)
                    job_links = []
                    seen_links = set()
                    
                    for link_elem in all_links:
                        href = link_elem["href"]
                        # We want hrefs like "/jobs/cst-training-ltd-c15suan9/junior-front-end-developer-j1tptb5u"
                        # and exclude sign-up, sign-in, etc.
                        if "/jobs/" in href and not any(x in href for x in ["sign-up", "sign-in", "types-of-remote-jobs", "/all", "terms", "privacy", "cookies"]):
                            # Normalize url
                            full_link = self.BASE_URL + href if href.startswith("/") else href
                            if full_link not in seen_links:
                                seen_links.add(full_link)
                                job_links.append((link_elem, full_link))
                                
                    logger.info(f"Remote.com: Found {len(job_links)} job links for '{keyword}'.")
                    
                    for idx, (link_elem, link) in enumerate(job_links):
                        try:
                            position = link_elem.get_text().strip()
                            if not position:
                                continue
                                
                            # Traverse up 3 parent nodes to reach the card containing company and location info
                            card = link_elem.parent.parent.parent
                            if not card:
                                continue
                                
                            strings = list(card.stripped_strings)
                            if not strings:
                                continue
                                
                            # Sift strings to extract company name
                            # Title is usually the first string, company name is the second
                            company = "Unknown Company"
                            if len(strings) > 1:
                                company = strings[1]
                                # If the second string happens to be "Quick apply", get the third one
                                if company.lower() == "quick apply" and len(strings) > 2:
                                    company = strings[2]
                                    
                            # Determine Location from strings
                            location = "Remote"
                            for s in strings:
                                if s.lower() in ["anywhere", "worldwide"] or any(loc in s.lower() for loc in ["us", "uk", "indonesia", "canada", "europe", "asia"]):
                                    location = s
                                    break
                                    
                            # Remote.com is always remote
                            work_type = "remote"
                            
                            # Determine Education from card details
                            education_min = "Not specified"
                            card_text = " ".join(strings).lower()
                            if "sarjana" in card_text or "bachelor" in card_text or "s1" in card_text:
                                education_min = "S1"
                            elif "diploma" in card_text or "d3" in card_text:
                                education_min = "D3"
                            elif "sma" in card_text or "smk" in card_text:
                                education_min = "SMA"
                                
                            if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                continue

                            # Fetch job details in a new page/tab or navigate
                            logger.info(f"Remote.com: Loading details page for '{position}' at '{company}'...")
                            await self.rate_limiter.delay()
                            
                            job_description = ""
                            try:
                                # Reuse page to load details
                                await page.goto(link, wait_until="networkidle", timeout=30000)
                                await page.wait_for_timeout(1500)
                                
                                detail_html = await page.content()
                                detail_soup = BeautifulSoup(detail_html, "html.parser")
                                
                                # Gather job description from sections or main elements
                                sections = detail_soup.find_all("section")
                                for sec in sections:
                                    sec_text = sec.get_text(separator="\n").strip()
                                    if any(h in sec_text.lower() for h in ["job description", "responsibilities", "requirements", "about", "what you'll do", "role"]):
                                        job_description += sec_text + "\n\n"
                                        
                                if not job_description:
                                    # Fallback to article or main
                                    main_content = detail_soup.find("article") or detail_soup.find("main")
                                    if main_content:
                                        job_description = main_content.get_text(separator="\n").strip()
                                        
                            except Exception as detail_err:
                                logger.warning(f"Remote.com: Failed to parse details page: {detail_err}")
                                
                            if not job_description:
                                job_description = f"Position: {position}\nCompany: {company}\nLocation: {location}\nFull details at: {link}"
                                
                            # Clean up description
                            job_description = job_description.strip()
                            
                            # Detect language
                            language = 'en' # Remote.com is primarily English
                            
                            job = JobListing(
                                company=company,
                                position=position,
                                link=link,
                                source_platform="Remote.com",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now()
                            )
                            listings.append(job)
                            
                            # Navigate back to search URL
                            await page.goto(url, wait_until="networkidle", timeout=60000)
                            await page.wait_for_timeout(1000)
                            
                        except Exception as card_err:
                            logger.error(f"Remote.com: Error parsing card: {card_err}")
                            # Try to make sure we're back at search URL
                            try:
                                await page.goto(url, wait_until="networkidle", timeout=30000)
                            except Exception:
                                pass
                            continue
                            
                except Exception as e:
                    logger.error(f"Remote.com: Search failed for keyword '{keyword}': {e}")
                    continue
                    
            await browser.close()
            
        return listings
