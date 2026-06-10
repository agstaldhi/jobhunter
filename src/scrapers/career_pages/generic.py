import datetime
import re
from typing import Dict, List, Optional
from urllib.parse import quote_plus, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger


class GenericCareerPageScraper(BaseScraper):
    """Generic scraper for company career pages listed in config.yaml."""

    DEFAULT_COMPANIES: Dict[str, Dict[str, object]] = {
        "tokopedia": {"name": "Tokopedia", "urls": ["https://www.tokopedia.com/careers/jobs", "https://www.tokopedia.com/careers"]},
        "shopee": {"name": "Shopee", "urls": ["https://careers.shopee.co.id/jobs", "https://careers.shopee.co.id"]},
        "gojek": {"name": "Gojek", "urls": ["https://www.gojek.com/careers", "https://www.gojek.io/careers"]},
        "traveloka": {"name": "Traveloka", "urls": ["https://www.traveloka.com/en-id/careers/jobs", "https://www.traveloka.com/en-id/careers"]},
        "bukalapak": {"name": "Bukalapak", "urls": ["https://careers.bukalapak.com"]},
        "blibli": {"name": "Blibli", "urls": ["https://www.blibli.com/page/karir"]},
        "grab": {"name": "Grab", "urls": ["https://www.grab.com/id/careers", "https://grab.careers/jobs"]},
        "ovo": {"name": "OVO", "urls": ["https://www.ovo.id/careers", "https://www.ovo.id/karir"]},
        "dana": {"name": "DANA", "urls": ["https://www.dana.id/career", "https://www.dana.id/karir"]},
        "tiket_com": {"name": "Tiket.com", "urls": ["https://www.tiket.com/careers", "https://www.tiket.com/karir"]},
        "bca": {"name": "Bank BCA", "urls": ["https://karir.bca.co.id/karir"]},
        "bank_mandiri": {"name": "Bank Mandiri", "urls": ["https://www.bankmandiri.co.id/karir", "https://career.bankmandiri.co.id"]},
        "bank_bri": {"name": "Bank BRI", "urls": ["https://e-recruitment.bri.co.id"]},
        "bank_bni": {"name": "Bank BNI", "urls": ["https://www.bni.co.id/id-id/karir"]},
        "google": {"name": "Google", "urls": ["https://www.google.com/about/careers/applications/jobs/results"]},
        "meta": {"name": "Meta", "urls": ["https://www.metacareers.com/jobs"]},
        "youtube": {"name": "YouTube", "urls": ["https://www.google.com/about/careers/applications/jobs/results/?company=YouTube"]},
        "microsoft": {"name": "Microsoft", "urls": ["https://jobs.careers.microsoft.com/global/en/search"]},
    }

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    JOB_PATH_HINTS = (
        "job",
        "jobs",
        "career",
        "careers",
        "karir",
        "vacancy",
        "recruitment",
        "position",
        "opening",
    )

    def __init__(self, config: dict):
        super().__init__(config)
        settings = config.get("source_settings", {}).get("career_pages", {})
        self.max_results_per_company = int(settings.get("max_results_per_company", 20))
        configured = settings.get("companies", {})
        self.company_catalog = {**self.DEFAULT_COMPANIES, **configured}

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        runtime_selection = self.config.get("_runtime_selected_career_pages")
        enabled_sources = self.config.get("sources", {}).get("career_pages", {})
        if runtime_selection:
            selected_companies = [key for key in runtime_selection if key in self.company_catalog]
        else:
            selected_companies = [
                key for key, enabled in enabled_sources.items()
                if enabled and key in self.company_catalog
            ]
        listings: List[JobListing] = []

        logger.info("Career Pages: Launching browser via Playwright...")
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
            )
            context = await browser.new_context(
                user_agent=self.HEADERS["User-Agent"],
                viewport={"width": 1280, "height": 800},
                locale="id-ID"
            )
            page = await context.new_page()
            
            async with httpx.AsyncClient(
                timeout=30,
                follow_redirects=True,
                headers=self.HEADERS,
            ) as client:
                for company_key in selected_companies:
                    company_cfg = self.company_catalog[company_key]
                    company_name = str(company_cfg.get("name", company_key.replace("_", " ").title()))
                    urls = company_cfg.get("urls", [])
                    logger.info(f"Career Pages: scanning {company_name} from {len(urls)} configured URL(s).")
    
                    from src.scrapers.career_pages.companies import COMPANY_SCRAPER_MAP
                    scraper_class = COMPANY_SCRAPER_MAP.get(company_key)
                    if scraper_class:
                        try:
                            logger.info(f"Career Pages: Using specialized scraper for {company_name}")
                            scraper_inst = scraper_class(self)
                            page_jobs = await scraper_inst.scrape(page, client, company_name, urls, keywords)
                            listings.extend(page_jobs[: self.max_results_per_company])
                            continue
                        except Exception as exc:
                            logger.warning(f"Career Pages: specialized scraper for {company_name} failed: {exc}. Falling back to generic scraper.")

                    for url in urls:
                        try:
                            # 1. Try JSON / Fast HTTPX first
                            logger.info(f"Career Pages: Trying fast HTTPX fetch for {company_name} at {url}")
                            response = await client.get(url)
                            if response.status_code < 400:
                                content_type = response.headers.get("content-type", "")
                                if "json" in content_type:
                                    logger.info(f"Career Pages: Detected JSON response for {company_name}")
                                    page_jobs = self._parse_json_payload(response.json(), company_name, url, keywords)
                                    listings.extend(page_jobs[: self.max_results_per_company])
                                    continue
                            
                            # 2. Fallback to Playwright rendering for dynamic HTML career pages
                            logger.info(f"Career Pages: Using Playwright rendering for {company_name} at {url}")
                            page_jobs = await self._scrape_company_url_playwright(page, client, company_name, str(url), keywords)
                            listings.extend(page_jobs[: self.max_results_per_company])
                        except Exception as exc:
                            logger.warning(f"Career Pages: failed scanning {company_name} at {url}: {exc}")
                        await self.rate_limiter.delay()
            
            await browser.close()
        return self._dedupe_in_memory(listings)

    async def _scrape_company_url_playwright(
        self,
        page,
        client: httpx.AsyncClient,
        company_name: str,
        url: str,
        keywords: List[str],
    ) -> List[JobListing]:
        logger.info(f"Career Pages: Navigating page to {url}")
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
        except Exception:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            except Exception as e:
                logger.warning(f"Career Pages: Timeout navigating to {url}: {e}")
                
        # Small wait for JS execution / rendering
        await page.wait_for_timeout(3000)
        
        html = await page.content()
        soup = BeautifulSoup(html, "lxml")
        
        links = self._extract_job_links(soup, url)
        logger.info(f"Career Pages: Found {len(links)} links on {company_name} page.")
        jobs: List[JobListing] = []

        for title, link in links[: self.max_results_per_company]:
            if not self._matches_keywords(title, "", keywords):
                continue

            # Pre-infer metadata for pre-filtering
            location = self._infer_location(title)
            work_type = self._infer_work_type(title)
            education_min = self._infer_education(title)
            if not self.should_keep_job(company_name, self._clean_title(title), link, location, work_type, education_min):
                continue

            description = await self._fetch_description(page, client, link)
            if not self._matches_keywords(title, description, keywords):
                continue

            from src.utils.lang_detector import detect_language
            language = detect_language(description or title)

            jobs.append(
                JobListing(
                    company=company_name,
                    position=self._clean_title(title),
                    link=link,
                    source_platform=f"{company_name} Career",
                    location=self._infer_location(description),
                    work_type=self._infer_work_type(description),
                    education_min=self._infer_education(description),
                    salary_range=self._infer_salary(description),
                    job_description=self._build_description(company_name, title, link, description),
                    language=language,
                    found_at=datetime.datetime.now(),
                )
            )

        return jobs

    def _parse_json_payload(
        self,
        payload,
        company_name: str,
        source_url: str,
        keywords: List[str],
    ) -> List[JobListing]:
        jobs = []
        for item in self._walk_json(payload):
            title = self._first_value(item, ("title", "position", "name", "jobTitle"))
            raw_link = self._first_value(item, ("url", "link", "absolute_url", "applyUrl", "jobUrl"))
            if not title:
                continue

            description = self._first_value(item, ("description", "content", "summary", "requirements")) or ""
            if not self._matches_keywords(title, description, keywords):
                continue

            link = urljoin(source_url, raw_link) if raw_link else source_url
            location = self._first_value(item, ("location", "city", "office", "country")) or self._infer_location(description)

            jobs.append(
                JobListing(
                    company=company_name,
                    position=self._clean_title(title),
                    link=link,
                    source_platform=f"{company_name} Career",
                    location=str(location),
                    work_type=self._infer_work_type(f"{location} {description}"),
                    education_min=self._infer_education(description),
                    salary_range=self._infer_salary(description),
                    job_description=self._build_description(company_name, title, link, description),
                    language=self._infer_language(description or title),
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs

    def _extract_job_links(self, soup: BeautifulSoup, base_url: str) -> List[tuple[str, str]]:
        candidates = []
        for anchor in soup.find_all("a", href=True):
            href = anchor.get("href", "").strip()
            text = anchor.get_text(" ", strip=True)
            if not href or not text or len(text) < 3:
                continue
            absolute_url = urljoin(base_url, href)
            parsed_path = urlparse(absolute_url).path.lower()
            if any(hint in parsed_path for hint in self.JOB_PATH_HINTS):
                candidates.append((text, absolute_url))
        return self._dedupe_pairs(candidates)

    async def _fetch_description(self, page, client: httpx.AsyncClient, url: str) -> str:
        description = ""
        # 1. Try fast HTTPX fetch first
        try:
            response = await client.get(url)
            if response.status_code < 400:
                soup = BeautifulSoup(response.text, "lxml")
                main = soup.find("main") or soup.find("article") or soup.body
                if main:
                    description = main.get_text("\n", strip=True)
        except Exception as exc:
            logger.debug(f"Career Pages: fast HTTPX fetch for description failed at {url}: {exc}")

        # 2. Fallback to Playwright rendering if HTTPX returned empty or very short text
        if len(description.strip()) < 150:
            logger.info(f"Career Pages: Falling back to Playwright rendering for detail page: {url}")
            try:
                new_page = await page.context.new_page()
                try:
                    await new_page.goto(url, wait_until="domcontentloaded", timeout=20000)
                except Exception as e:
                    logger.warning(f"Career Pages: Timeout loading detail page {url}: {e}")
                
                await new_page.wait_for_timeout(2000)
                
                detail_html = await new_page.content()
                soup = BeautifulSoup(detail_html, "lxml")
                main = soup.find("main") or soup.find("article") or soup.body
                if main:
                    description = main.get_text("\n", strip=True)
                await new_page.close()
            except Exception as exc:
                logger.warning(f"Career Pages: Playwright detail page rendering failed for {url}: {exc}")

        return description

    def _walk_json(self, value):
        if isinstance(value, dict):
            if any(key in value for key in ("title", "position", "jobTitle", "name")):
                yield value
            for child in value.values():
                yield from self._walk_json(child)
        elif isinstance(value, list):
            for child in value:
                yield from self._walk_json(child)

    def _first_value(self, item: dict, keys: tuple[str, ...]) -> Optional[str]:
        for key in keys:
            value = item.get(key)
            if isinstance(value, dict):
                nested = self._first_value(value, ("name", "title", "label"))
                if nested:
                    return nested
            elif value:
                return str(value)
        return None

    def _matches_keywords(self, title: str, description: str, keywords: List[str]) -> bool:
        if not keywords:
            return True
        haystack = f"{title} {description}".lower()
        return any(keyword.lower() in haystack for keyword in keywords)

    def _build_description(self, company: str, title: str, link: str, description: str) -> str:
        description = description.strip() or "No description available from career page."
        return f"Position: {title}\nCompany: {company}\nLink: {link}\n\n{description}"

    def _clean_title(self, title: str) -> str:
        cleaned = re.sub(r"\s+", " ", title).strip()
        return cleaned[:160]

    def _infer_location(self, text: str) -> str:
        lowered = text.lower()
        for location in self.config.get("search", {}).get("locations_indonesia", []):
            if location.lower() in lowered:
                return location
        if "remote" in lowered or "work from anywhere" in lowered:
            return "Remote"
        return "Indonesia"

    def _infer_work_type(self, text: str) -> str:
        lowered = text.lower()
        if any(term in lowered for term in ("remote", "wfh", "work from home", "work from anywhere")):
            return "remote"
        if "hybrid" in lowered:
            return "hybrid"
        return "onsite"

    def _infer_education(self, text: str) -> str:
        lowered = text.lower()
        if any(term in lowered for term in ("s2", "master", "magister")):
            return "S2"
        if any(term in lowered for term in ("s1", "bachelor", "sarjana")):
            return "S1"
        if any(term in lowered for term in ("d3", "diploma")):
            return "D3"
        if any(term in lowered for term in ("sma", "smk", "high school")):
            return "SMA"
        return "Not specified"

    def _infer_language(self, text: str) -> str:
        lowered = text.lower()
        english_markers = ("responsibilities", "requirements", "qualifications", "apply now")
        return "en" if any(marker in lowered for marker in english_markers) else "id"

    def _dedupe_pairs(self, pairs: List[tuple[str, str]]) -> List[tuple[str, str]]:
        seen = set()
        deduped = []
        for title, link in pairs:
            key = (title.lower(), link.lower())
            if key not in seen:
                seen.add(key)
                deduped.append((title, link))
        return deduped

    def _dedupe_in_memory(self, jobs: List[JobListing]) -> List[JobListing]:
        seen = set()
        deduped = []
        for job in jobs:
            key = (job.company.lower(), job.position.lower(), job.link.lower())
            if key not in seen:
                seen.add(key)
                deduped.append(job)
        return deduped
