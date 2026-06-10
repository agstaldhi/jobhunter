import datetime
import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup

from src.scrapers.base import JobListing
from src.utils.logger import logger
from src.utils.lang_detector import detect_language
from src.scrapers.career_pages.companies.base_company import BaseCompanyScraper

class SelectorCompanyScraper(BaseCompanyScraper):
    """Declarative, selector-driven scraper for company career pages."""
    
    wait_selector: str = "body"
    link_selector: str = "a"
    title_selector: Optional[str] = None
    location_selector: Optional[str] = None
    href_pattern: Optional[str] = None

    async def scrape(
        self,
        page,
        client: httpx.AsyncClient,
        company_name: str,
        urls: List[str],
        keywords: List[str]
    ) -> List[JobListing]:
        jobs: List[JobListing] = []
        
        for url in urls:
            logger.info(f"Career Pages [{company_name}]: Navigating to {url}")
            try:
                try:
                    await page.goto(url, wait_until="networkidle", timeout=30000)
                except Exception:
                    await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                
                # Wait for target selectors to render
                if self.wait_selector and self.wait_selector != "body":
                    try:
                        await page.wait_for_selector(self.wait_selector, timeout=15000)
                    except Exception as e:
                        logger.warning(f"Career Pages [{company_name}]: Timeout waiting for selector '{self.wait_selector}': {e}")
                
                # Small wait for JS execution / rendering
                await page.wait_for_timeout(3000)
                
                html = await page.content()
                soup = BeautifulSoup(html, "lxml")
                
                # Extract candidates matching the link selector
                candidates = []
                for anchor in soup.select(self.link_selector):
                    href = anchor.get("href", "").strip()
                    if not href:
                        continue
                    
                    text = anchor.get_text(" ", strip=True)
                    absolute_url = urljoin(url, href)
                    
                    # Filter by href pattern if specified
                    if self.href_pattern and self.href_pattern not in absolute_url.lower():
                        continue
                        
                    # Skip anchor links or other irrelevant schemes
                    if not absolute_url.startswith("http"):
                        continue
                        
                    candidates.append((text, absolute_url))
                
                # Deduplicate candidates
                seen_candidates = set()
                deduped_candidates = []
                for text, link in candidates:
                    key = (text.lower(), link.lower())
                    if key not in seen_candidates:
                        seen_candidates.add(key)
                        deduped_candidates.append((text, link))
                
                logger.info(f"Career Pages [{company_name}]: Found {len(deduped_candidates)} potential job links.")
                
                for title, link in deduped_candidates[:self.parent.max_results_per_company]:
                    if not self._matches_keywords(title, "", keywords):
                        continue
                    
                    # Pre-infer metadata for pre-filtering
                    location = self.parent._infer_location(title)
                    work_type = self.parent._infer_work_type(title)
                    education_min = self.parent._infer_education(title)
                    if not self.should_keep_job(company_name, self.parent._clean_title(title), link, location, work_type, education_min):
                        continue
                        
                    # Fetch detail page description
                    description = await self.parent._fetch_description(page, client, link)
                    if not self._matches_keywords(title, description, keywords):
                        continue
                    
                    language = detect_language(description or title)
                    
                    # Infer metadata
                    location = self.parent._infer_location(description)
                    work_type = self.parent._infer_work_type(description)
                    education_min = self.parent._infer_education(description)
                    salary_range = self.parent._infer_salary(description)
                    
                    jobs.append(
                        JobListing(
                            company=company_name,
                            position=self.parent._clean_title(title),
                            link=link,
                            source_platform=f"{company_name} Career",
                            location=location,
                            work_type=work_type,
                            education_min=education_min,
                            salary_range=salary_range,
                            job_description=self.parent._build_description(company_name, title, link, description),
                            language=language,
                            found_at=datetime.datetime.now(),
                        )
                    )
            except Exception as e:
                logger.error(f"Career Pages [{company_name}]: Error scraping URL {url}: {e}")
                
        return jobs

    def _matches_keywords(self, title: str, description: str, keywords: List[str]) -> bool:
        if not keywords:
            return True
        haystack = f"{title} {description}".lower()
        return any(keyword.lower() in haystack for keyword in keywords)


# ==========================================
# Specialized Company Scraper Implementations
# ==========================================

class TokopediaCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/careers/jobs/detail/'], a[href*='/careers/detail/']"
    link_selector = "a[href*='/careers/jobs/detail/'], a[href*='/careers/detail/']"
    href_pattern = "careers"

class ShopeeCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/job-detail']"
    link_selector = "a[href*='/job-detail']"

class GojekCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/careers/jobs/'], a[href*='/careers/job/']"
    link_selector = "a[href*='/careers/jobs/'], a[href*='/careers/job/']"

class TravelokaCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/careers/jobs/'], a[href*='/careers/']"
    link_selector = "a[href*='/careers/jobs/'], a[href*='/careers/']"
    href_pattern = "careers"

class BukalapakCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='lever.co/bukalapak']"
    link_selector = "a[href*='lever.co/bukalapak']"

class BlibliCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "karir"

class GrabCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='grab.careers/jobs/']"
    link_selector = "a[href*='grab.careers/jobs/']"

class OvoCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "career"

class DanaCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "career"

class TiketComCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "career"

class BcaCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/karir/detail/']"
    link_selector = "a[href*='/karir/detail/']"

class BankMandiriCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "career"

class BankBriCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "recruitment"

class BankBniCareerScraper(SelectorCompanyScraper):
    wait_selector = "a"
    link_selector = "a"
    href_pattern = "karir"

class GoogleCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/jobs/results/']"
    link_selector = "a[href*='/jobs/results/']"

class MetaCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/jobs/']"
    link_selector = "a[href*='/jobs/']"

class YouTubeCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/jobs/results/']"
    link_selector = "a[href*='/jobs/results/']"

class MicrosoftCareerScraper(SelectorCompanyScraper):
    wait_selector = "a[href*='/job/']"
    link_selector = "a[href*='/job/']"
