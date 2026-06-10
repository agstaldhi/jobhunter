import datetime
import re
from typing import List

import httpx
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper, JobListing
from src.utils.logger import logger


class TelegramGroupsScraper(BaseScraper):
    """Scrapes public Telegram channel preview pages configured for job postings."""

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }
    DEFAULT_GROUPS = ["lokerid", "lowongankerjaID", "lokerprogrammer"]

    def __init__(self, config: dict):
        super().__init__(config)
        settings = config.get("source_settings", {}).get("osint", {}).get("telegram_groups", {})
        self.groups = [group.lstrip("@") for group in settings.get("groups", self.DEFAULT_GROUPS)]
        self.max_posts_per_group = int(settings.get("max_posts_per_group", 20))

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        listings: List[JobListing] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=self.HEADERS) as client:
            for group in self.groups:
                url = f"https://t.me/s/{group}"
                logger.info(f"Telegram OSINT: scanning public channel preview {url}")
                try:
                    response = await client.get(url)
                    if response.status_code >= 400:
                        logger.warning(f"Telegram OSINT: {url} returned HTTP {response.status_code}")
                        continue
                    
                    # Warn if Telegram redirects away from the preview (e.g. for groups rather than channels)
                    if "/s/" not in str(response.url):
                        logger.warning(
                            f"Telegram OSINT: Preview page redirected to {response.url}. "
                            f"@{group} might be a group rather than a channel, which cannot be scraped via t.me/s/ preview. "
                            "Skipping this group."
                        )
                        continue
                        
                    listings.extend(self._parse_channel(group, response.text, keywords))
                except Exception as exc:
                    logger.warning(f"Telegram OSINT: failed scanning @{group}: {exc}")
                await self.rate_limiter.delay()
        return listings

    def _parse_channel(self, group: str, html: str, keywords: List[str]) -> List[JobListing]:
        soup = BeautifulSoup(html, "lxml")
        jobs = []
        for message in soup.select(".tgme_widget_message")[: self.max_posts_per_group]:
            text_el = message.select_one(".tgme_widget_message_text")
            if not text_el:
                continue
            text = text_el.get_text("\n", strip=True)
            if not self._is_job_post(text, keywords):
                continue
            message_link = message.get("data-post")
            link = f"https://t.me/{message_link}" if message_link else f"https://t.me/s/{group}"
            position = self._infer_position(text, keywords)

            jobs.append(
                JobListing(
                    company=self._infer_company(text),
                    position=position,
                    link=link,
                    source_platform=f"OSINT: Telegram @{group}",
                    location=self._infer_location(text),
                    work_type=self._infer_work_type(text),
                    education_min=self._infer_education(text),
                    salary_range=self._infer_salary(text),
                    job_description=text,
                    language="id",
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs

    def _is_job_post(self, text: str, keywords: List[str]) -> bool:
        lowered = text.lower()
        job_terms = ("lowongan", "loker", "hiring", "dibutuhkan", "recruitment", "kirim cv")
        if not any(term in lowered for term in job_terms):
            return False
        return not keywords or any(keyword.lower() in lowered for keyword in keywords)

    def _infer_position(self, text: str, keywords: List[str]) -> str:
        lowered = text.lower()
        # 1. Search for keywords in order of search configuration
        for keyword in keywords:
            if keyword.lower() in lowered:
                return keyword
                
        # 2. Search for common patterns like "posisi: [Name]", "role: [Name]", "jabatan: [Name]"
        patterns = [
            r"(?:posisi|role|jabatan|position)\s*[:\-]\s*([A-Za-z0-9&\.\s/+-]{2,50})",
            r"hiring\s+([A-Za-z0-9&\.\s/+-]{2,50})"
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match:
                return match.group(1).strip().strip(" -:,")
                
        # 3. Fallback: find the first line that is not purely uppercase/emoji/announcement
        for line in text.splitlines():
            line_clean = line.strip()
            if not line_clean:
                continue
            # Ignore announcement banners
            if any(term in line_clean.lower() for term in ["lowongan", "hiring", "loker", "📢", "info", "terbaru", "open"]):
                continue
            if len(line_clean) > 5 and len(line_clean) < 80:
                return line_clean
                
        return "Job Opening"

    def _infer_company(self, text: str) -> str:
        patterns = [
            r"\b(?:pt|pt\.)\s+([A-Z][A-Za-z0-9&\.\s]{2,50})",
            r"(?:di|at|perusahaan)\s+([A-Z][A-Za-z0-9&\.\s]{2,50})",
            r"(?:company|pt|employer)\s*[:\-]\s*([A-Za-z0-9&\.\s]{2,50})",
            r"\b([A-Z][A-Za-z0-9&\.\s]{2,50})\s+(?:ltd|inc|tbk|group)\b"
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1).strip().strip(" -:,")
        return "Unknown Company"

    def _infer_location(self, text: str) -> str:
        lowered = text.lower()
        for location in self.config.get("search", {}).get("locations_indonesia", []):
            if location.lower() in lowered:
                return location
        return "Remote" if "remote" in lowered or "wfh" in lowered else "Indonesia"

    def _infer_work_type(self, text: str) -> str:
        lowered = text.lower()
        if "remote" in lowered or "wfh" in lowered:
            return "remote"
        if "hybrid" in lowered:
            return "hybrid"
        return "onsite"

    def _infer_education(self, text: str) -> str:
        lowered = text.lower()
        if "s1" in lowered or "sarjana" in lowered:
            return "S1"
        if "d3" in lowered or "diploma" in lowered:
            return "D3"
        if "sma" in lowered or "smk" in lowered:
            return "SMA"
        return "Not specified"

    def _infer_salary(self, text: str):
        match = re.search(r"(?:rp|idr)\s?[0-9][0-9\.,\s]*(?:-|s/d|to)?\s?(?:rp|idr)?\s?[0-9\.,\s]*", text, re.I)
        return match.group(0).strip() if match else None

