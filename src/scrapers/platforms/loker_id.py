import datetime
import httpx
from typing import List
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class LokerIdScraper(BaseScraper):
    """Scraper for Loker.id job search.

    Search results are server-rendered HTML. Each job card is an <article>
    element, and the detail page body is cleanly grouped inside
    ``div.lg:col-span-4``.  We use Playwright to render the list page (for
    JS-injected pagination helpers) and httpx to fetch individual detail pages.
    """

    BASE_URL = "https://www.loker.id"
    SEARCH_URL = "https://www.loker.id/cari-lowongan-kerja?q={keyword}"
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Scrapes Loker.id via Playwright (list) + httpx (detail pages)."""
        listings = []

        logger.info("Loker.id: Launching browser via Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=self.HEADERS["User-Agent"],
                viewport={"width": 1280, "height": 900},
            )
            page = await context.new_page()

            async with httpx.AsyncClient(
                timeout=30, follow_redirects=True, headers=self.HEADERS
            ) as client:
                for keyword in keywords:
                    formatted_kw = keyword.replace(" ", "+")
                    url = self.SEARCH_URL.format(keyword=formatted_kw)
                    logger.info(f"Loker.id: Navigating to: {url}")

                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)

                        # Wait for article cards
                        try:
                            await page.wait_for_selector("article.card", timeout=15000)
                        except Exception:
                            logger.warning(
                                f"Loker.id: No 'article.card' rendered for '{keyword}'. "
                                "Attempting fallback parse."
                            )

                        html = await page.content()
                        soup = BeautifulSoup(html, "html.parser")

                        # Primary: article.card  |  Fallback: any <article>
                        cards = soup.select("article.card") or soup.find_all("article")

                        logger.info(
                            f"Loker.id: Found {len(cards)} job cards for '{keyword}'."
                        )

                        for card in cards:
                            try:
                                # --- Title & Link ---
                                # Loker.id cards wrap the job title in an <a> that ends with .html
                                link_elem = card.find(
                                    "a",
                                    href=lambda h: h and h.endswith(".html"),
                                )
                                if not link_elem:
                                    link_elem = card.find("a", href=True)
                                if not link_elem:
                                    continue

                                raw_href = link_elem.get("href", "")
                                link = (
                                    self.BASE_URL + raw_href
                                    if raw_href.startswith("/")
                                    else raw_href
                                )

                                # Title from link text or card heading
                                heading_elem = card.find(["h2", "h3", "h4"])
                                position = (
                                    heading_elem.get_text().strip()
                                    if heading_elem
                                    else link_elem.get_text().strip()
                                )
                                if not position:
                                    continue

                                # --- Company ---
                                company_elem = card.find(
                                    class_=lambda c: c and "company" in c.lower()
                                ) or card.find(
                                    "span", class_=lambda c: c and "employer" in c.lower()
                                )
                                # Fallback: second <a> in the card often links to the company
                                if not company_elem:
                                    all_links = card.find_all("a", href=True)
                                    if len(all_links) > 1:
                                        company_elem = all_links[1]
                                company = (
                                    company_elem.get_text().strip()
                                    if company_elem
                                    else "Unknown Company"
                                )

                                # --- Location ---
                                location_elem = card.find(
                                    class_=lambda c: c and "location" in c.lower()
                                ) or card.find("i", class_=lambda c: c and "pin" in c.lower())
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

                                # --- Fetch Job Description from detail page ---
                                logger.info(
                                    f"Loker.id: Fetching job description for '{position}' at '{company}'..."
                                )
                                await self.rate_limiter.delay()

                                job_description = ""
                                try:
                                    resp = await client.get(link)
                                    if resp.status_code == 200:
                                        desc_soup = BeautifulSoup(resp.content, "html.parser")

                                        # Primary container: div.lg:col-span-4 (Loker.id detail layout)
                                        desc_elem = desc_soup.select_one("div.lg\\:col-span-4")
                                        if not desc_elem:
                                            # Fallbacks
                                            desc_elem = (
                                                desc_soup.find("div", class_=lambda c: c and "description" in c.lower())
                                                or desc_soup.find("article")
                                                or desc_soup.find("main")
                                            )
                                        if desc_elem:
                                            job_description = desc_elem.get_text(
                                                separator="\n"
                                            ).strip()
                                except Exception as desc_err:
                                    logger.warning(
                                        f"Loker.id: Could not fetch description for '{position}': {desc_err}"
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
                                    source_platform="Loker.id",
                                    location=location,
                                    work_type=work_type,
                                    education_min=education_min,
                                    job_description=job_description,
                                    language=language,
                                    found_at=datetime.datetime.now(),
                                )
                                listings.append(job)

                            except Exception as card_err:
                                logger.error(f"Loker.id: Error parsing card: {card_err}")
                                continue

                    except Exception as nav_err:
                        logger.error(
                            f"Loker.id: Navigation failed for keyword '{keyword}': {nav_err}"
                        )
                        continue

            await browser.close()

        return listings
