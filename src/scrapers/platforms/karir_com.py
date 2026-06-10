import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class KarirComScraper(BaseScraper):
    """Scraper for Karir.com job search.

    Karir.com is a React SPA that renders job cards on the client side.
    The site also uses an expired / invalid TLS certificate, so we must
    disable HTTPS verification in the Playwright browser context.
    """

    BASE_URL = "https://www.karir.com"
    SEARCH_URL = "https://www.karir.com/search?q={keyword}"
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    # CSS selectors for the Karir.com job list page
    _CARD_SELECTORS = [
        "div.vacancy-item",
        "div[class*='VacancyCard']",
        "div[class*='JobCard']",
        "article.job-card",
        "li.job-item",
    ]

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes jobs from Karir.com using Playwright (ignores HTTPS errors)."""
        listings = []

        logger.info("Karir.com: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=self.HEADERS["User-Agent"],
                viewport={"width": 1280, "height": 900},
                ignore_https_errors=True,  # Karir.com has SSL cert issues
            )

            page = await context.new_page()

            for keyword in keywords:
                formatted_kw = keyword.replace(" ", "+")
                url = self.SEARCH_URL.format(keyword=formatted_kw)
                logger.info(f"Karir.com: Navigating to: {url}")

                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)

                    # Try to wait for any known job-card selector
                    card_selector_found = None
                    for selector in self._CARD_SELECTORS:
                        try:
                            await page.wait_for_selector(selector, timeout=8000)
                            card_selector_found = selector
                            break
                        except Exception:
                            continue

                    if not card_selector_found:
                        logger.warning(
                            f"Karir.com: No job cards rendered for '{keyword}'. "
                            "Falling back to full HTML parse."
                        )

                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")

                    # Find job cards
                    cards = []
                    if card_selector_found:
                        cards = soup.select(card_selector_found)
                    if not cards:
                        # Broad fallback: look for links that contain /lowongan/ or /vacancy/
                        link_elems = soup.find_all(
                            "a", href=lambda h: h and ("/lowongan/" in h or "/vacancy/" in h)
                        )
                        logger.info(
                            f"Karir.com: Fallback — found {len(link_elems)} vacancy links for '{keyword}'."
                        )
                        cards = [elem.find_parent("div") or elem for elem in link_elems]

                    logger.info(f"Karir.com: Found {len(cards)} job cards for '{keyword}'.")

                    async with httpx.AsyncClient(
                        timeout=30,
                        follow_redirects=True,
                        verify=False,  # nosec — Karir.com SSL issues
                    ) as client:
                        for card in cards:
                            try:
                                # --- Title & Link ---
                                link_elem = card.find(
                                    "a",
                                    href=lambda h: h and (
                                        "/lowongan/" in h or "/vacancy/" in h or "/job/" in h
                                    ),
                                )
                                if not link_elem:
                                    # Try generic <a> inside card
                                    link_elem = card.find("a", href=True)
                                if not link_elem:
                                    continue

                                raw_href = link_elem.get("href", "")
                                link = (
                                    self.BASE_URL + raw_href
                                    if raw_href.startswith("/")
                                    else raw_href
                                )
                                if not link or link == self.BASE_URL:
                                    link = url  # Fallback to search URL

                                # Position: try heading, then link text
                                position_elem = card.find(["h2", "h3", "h4"])
                                position = (
                                    position_elem.get_text().strip()
                                    if position_elem
                                    else link_elem.get_text().strip()
                                )
                                if not position:
                                    continue

                                # --- Company ---
                                company_elem = card.find(
                                    class_=lambda c: c and (
                                        "company" in c.lower() or "employer" in c.lower()
                                    )
                                )
                                company = (
                                    company_elem.get_text().strip()
                                    if company_elem
                                    else "Unknown Company"
                                )

                                # --- Location ---
                                location_elem = card.find(
                                    class_=lambda c: c and "location" in c.lower()
                                )
                                location = (
                                    location_elem.get_text().strip()
                                    if location_elem
                                    else "Indonesia"
                                )

                                # --- Work Type & Education from card text ---
                                card_text = card.get_text().lower()
                                work_type = "onsite"
                                if "remote" in card_text or "wfh" in card_text:
                                    work_type = "remote"
                                elif "hybrid" in card_text:
                                    work_type = "hybrid"

                                education_min = "Not specified"
                                if "sarjana" in card_text or "bachelor" in card_text or " s1" in card_text:
                                    education_min = "S1"
                                elif "diploma" in card_text or "d3" in card_text:
                                    education_min = "D3"
                                elif "sma" in card_text or "smk" in card_text or "high school" in card_text:
                                    education_min = "SMA"

                                if not self.should_keep_job(company, position, link, location, work_type, education_min):
                                    continue

                                # --- Fetch Job Description ---
                                logger.info(
                                    f"Karir.com: Fetching job description for '{position}' at '{company}'..."
                                )
                                await self.rate_limiter.delay()

                                job_description = ""
                                try:
                                    resp = await client.get(link, headers=self.HEADERS)
                                    if resp.status_code == 200:
                                        desc_soup = BeautifulSoup(resp.content, "html.parser")
                                        # Try standard description containers
                                        desc_elem = (
                                            desc_soup.find("div", class_=lambda c: c and "description" in c.lower())
                                            or desc_soup.find("section", class_=lambda c: c and "description" in c.lower())
                                            or desc_soup.find("div", id=lambda i: i and "description" in i.lower())
                                            or desc_soup.find("main")
                                        )
                                        if desc_elem:
                                            job_description = desc_elem.get_text(separator="\n").strip()
                                except Exception as desc_err:
                                    logger.warning(
                                        f"Karir.com: Could not fetch description for '{position}': {desc_err}"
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
                                    source_platform="Karir.com",
                                    location=location,
                                    work_type=work_type,
                                    education_min=education_min,
                                    job_description=job_description,
                                    language=language,
                                    found_at=datetime.datetime.now(),
                                )
                                listings.append(job)

                            except Exception as card_err:
                                logger.error(f"Karir.com: Error parsing card: {card_err}")
                                continue

                except Exception as nav_err:
                    logger.error(
                        f"Karir.com: Navigation failed for keyword '{keyword}': {nav_err}"
                    )
                    continue

            await browser.close()

        return listings
