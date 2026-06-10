import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class LinkedInScraper(BaseScraper):
    """Scraper for LinkedIn Jobs (guest/public search mode).

    LinkedIn heavily rate-limits and blocks bots. This implementation uses
    the public jobs search endpoint which does NOT require authentication.
    Failures are caught gracefully per-card to avoid crashing the loop.
    """

    BASE_URL = "https://www.linkedin.com"
    SEARCH_URL = (
        "https://www.linkedin.com/jobs/search"
        "?keywords={keyword}&location=Indonesia&f_TPR=r86400&position=1&pageNum=0"
    )
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes LinkedIn public job search results via Playwright."""
        listings = []

        logger.info("LinkedIn: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-infobars",
                ]
            )
            
            context_args = {
                "user_agent": self.HEADERS["User-Agent"],
                "viewport": {"width": 1280, "height": 900},
                "locale": "id-ID",
            }
            
            # Read proxy settings from configuration if available
            linkedin_settings = self.config.get("source_settings", {}).get("platforms", {}).get("linkedin", {})
            proxy_settings = linkedin_settings.get("proxy")
            if proxy_settings:
                context_args["proxy"] = proxy_settings
                
            context = await browser.new_context(**context_args)
            
            # Load session cookies from file if it exists
            import os
            import json
            cookie_path = "config/linkedin_cookies.json"
            if os.path.exists(cookie_path):
                try:
                    with open(cookie_path, "r", encoding="utf-8") as f:
                        cookies = json.load(f)
                        await context.add_cookies(cookies)
                    logger.info("LinkedIn: Loaded session cookies from config/linkedin_cookies.json")
                except Exception as ce:
                    logger.error(f"LinkedIn: Failed to load cookies: {ce}")
            else:
                logger.warning("LinkedIn: Cookies file not found at config/linkedin_cookies.json. Scraper will run in guest mode.")
            
            page = await context.new_page()

            for keyword in keywords:
                formatted_kw = keyword.replace(" ", "%20")
                url = self.SEARCH_URL.format(keyword=formatted_kw)
                logger.info(f"LinkedIn: Navigating to: {url}")

                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)

                    # Wait for job cards to appear
                    try:
                        await page.wait_for_selector(
                            "ul.jobs-search__results-list li", timeout=20000
                        )
                    except Exception:
                        logger.warning(
                            f"LinkedIn: No job cards rendered for '{keyword}'. "
                            "Possibly blocked or no results."
                        )
                        continue

                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")

                    # LinkedIn public search uses <ul class="jobs-search__results-list">
                    job_cards = soup.select("ul.jobs-search__results-list li")
                    if not job_cards:
                        # Fallback: try generic card selectors
                        job_cards = soup.find_all("div", class_=lambda c: c and "job-search-card" in c)

                    logger.info(
                        f"LinkedIn: Found {len(job_cards)} job cards for '{keyword}'."
                    )

                    for card in job_cards:
                        try:
                            # --- Title & Link ---
                            title_elem = card.find("a", class_=lambda c: c and "job-card-list__title" in c)
                            if not title_elem:
                                title_elem = card.find("h3", class_=lambda c: c and "base-search-card__title" in c)
                            if not title_elem:
                                continue

                            position = title_elem.get_text().strip()
                            raw_link = title_elem.get("href", "")
                            # Strip tracking params — keep up to '?'
                            link = raw_link.split("?")[0] if raw_link else ""
                            if not link:
                                link = url

                            # --- Company ---
                            company_elem = card.find(
                                class_=lambda c: c and "base-search-card__subtitle" in c
                            ) or card.find("h4", class_=lambda c: c and "base-search-card__subtitle" in c)
                            company = company_elem.get_text().strip() if company_elem else "Unknown Company"

                            # --- Location ---
                            location_elem = card.find(
                                class_=lambda c: c and "job-search-card__location" in c
                            ) or card.find(
                                "span", class_=lambda c: c and "base-search-card__metadata" in c
                            )
                            location = location_elem.get_text().strip() if location_elem else "Indonesia"

                            # --- Work Type from card text ---
                            card_text = card.get_text().lower()
                            work_type = "onsite"
                            if "remote" in card_text or "wfh" in card_text:
                                work_type = "remote"
                            elif "hybrid" in card_text:
                                work_type = "hybrid"

                            # --- Education Min from card text ---
                            education_min = "Not specified"
                            if "sarjana" in card_text or "bachelor" in card_text or " s1" in card_text:
                                education_min = "S1"
                            elif "diploma" in card_text or "d3" in card_text:
                                education_min = "D3"
                            elif "sma" in card_text or "smk" in card_text or "high school" in card_text:
                                education_min = "SMA"
                            if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                continue

                            # --- Job Description (fetch detail page) ---
                            logger.info(
                                f"LinkedIn: Fetching job description for '{position}' at '{company}'..."
                            )
                            await self.rate_limiter.delay()

                            job_description = ""
                            try:
                                async with httpx.AsyncClient(
                                    timeout=30, follow_redirects=True
                                ) as client:
                                    resp = await client.get(link, headers=self.HEADERS)
                                    if resp.status_code == 200:
                                        desc_soup = BeautifulSoup(resp.content, "html.parser")
                                        desc_elem = desc_soup.find(
                                            "div", class_=lambda c: c and "description__text" in c
                                        ) or desc_soup.find(
                                            "div", class_=lambda c: c and "show-more-less-html__markup" in c
                                        )
                                        if desc_elem:
                                            job_description = desc_elem.get_text(
                                                separator="\n"
                                            ).strip()
                            except Exception as desc_err:
                                logger.warning(
                                    f"LinkedIn: Could not fetch description for '{position}': {desc_err}"
                                )

                            if not job_description:
                                job_description = (
                                    f"Position: {position}\n"
                                    f"Company: {company}\n"
                                    f"Location: {location}\n"
                                    f"Details at: {link}"
                                )

                            # --- Language Detection ---
                            language = "id"
                            # Detect language robustly using stop-word frequency
                            language = detect_language(job_description)

                            job = JobListing(
                                company=company,
                                position=position,
                                link=link,
                                source_platform="LinkedIn",
                                location=location,
                                work_type=work_type,
                                education_min=education_min,
                                job_description=job_description,
                                language=language,
                                found_at=datetime.datetime.now(),
                            )
                            listings.append(job)

                        except Exception as card_err:
                            logger.error(f"LinkedIn: Error parsing card: {card_err}")
                            continue

                except Exception as nav_err:
                    logger.error(
                        f"LinkedIn: Navigation failed for keyword '{keyword}': {nav_err}"
                    )
                    continue

            await browser.close()

        return listings
