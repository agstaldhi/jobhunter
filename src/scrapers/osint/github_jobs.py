import datetime
import re
from typing import List
from urllib.parse import quote_plus

import httpx

from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class GithubJobsScraper(BaseScraper):
    """Finds job posts in public GitHub issues and repositories."""

    SEARCH_URL = "https://api.github.com/search/issues?q={query}&per_page={per_page}"
    HEADERS = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "JobHunterCLI/1.0",
    }

    def __init__(self, config: dict):
        super().__init__(config)
        settings = config.get("source_settings", {}).get("osint", {}).get("github_jobs", {})
        self.max_positions = int(settings.get("max_positions", 6))
        self.max_results_per_query = int(settings.get("max_results_per_query", 5))

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        listings: List[JobListing] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=self.HEADERS) as client:
            for position in keywords[: self.max_positions]:
                query = f'"{position}" (hiring OR "job opening" OR loker OR lowongan) in:title,body'
                url = self.SEARCH_URL.format(query=quote_plus(query), per_page=self.max_results_per_query)
                logger.info(f"GitHub Jobs OSINT: searching issues for {position}")
                try:
                    response = await client.get(url)
                    if response.status_code >= 400:
                        logger.warning(f"GitHub Jobs OSINT: API returned HTTP {response.status_code}: {response.text[:200]}")
                        continue
                    listings.extend(self._parse_items(response.json().get("items", []), position))
                except Exception as exc:
                    logger.warning(f"GitHub Jobs OSINT: query failed for {position}: {exc}")
                await self.rate_limiter.delay()
        return self._dedupe(listings)

    def _parse_items(self, items: list, position: str) -> List[JobListing]:
        jobs = []
        for item in items:
            title = item.get("title") or position
            body = item.get("body") or ""
            repo_url = item.get("repository_url", "")
            repo_name = repo_url.rsplit("/", 1)[-1] if repo_url else "GitHub"
            
            inferred_company = self._infer_company(title, body, repo_name)
            inferred_position = self._infer_position(title, body, position)
            
            jobs.append(
                JobListing(
                    company=inferred_company,
                    position=inferred_position,
                    link=item.get("html_url", ""),
                    source_platform="OSINT: GitHub Jobs",
                    location=self._infer_location(body),
                    work_type=self._infer_work_type(body),
                    education_min=self._infer_education(body),
                    job_description=f"{title}\n\n{body}",
                    language=detect_language(body or title),
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs

    def _infer_company(self, title: str, body: str, repo_name: str) -> str:
        # Try to find PT/Company Name pattern in title or body
        patterns = [
            r"\b(?:pt|pt\.)\s+([A-Z][A-Za-z0-9&\.\s]{2,50})",
            r"(?:di|at|perusahaan)\s+([A-Z][A-Za-z0-9&\.\s]{2,50})",
            r"(?:company|pt|employer)\s*[:\-]\s*([A-Za-z0-9&\.\s]{2,50})",
            r"\b([A-Z][A-Za-z0-9&\.\s]{2,50})\s+(?:ltd|inc|tbk|group)\b"
        ]
        for pattern in patterns:
            match = re.search(pattern, title)
            if not match:
                match = re.search(pattern, body[:1000])
            if match:
                return match.group(1).strip().strip(" -:,")
        
        # Fallback to repo name if it's not a generic list repo
        if repo_name.lower() not in ["jobs", "careers", "hiring", "job-board", "awesome-indonesia-jobs", "github"]:
            return repo_name.replace("-", " ").title()
        return "Unknown Company"

    def _infer_position(self, title: str, body: str, fallback_position: str) -> str:
        lowered_title = title.lower()
        lowered_body = body.lower()
        
        # 1. Search for common patterns in title like "posisi: [Name]", "role: [Name]"
        patterns = [
            r"(?:posisi|role|jabatan|position)\s*[:\-]\s*([A-Za-z0-9&\.\s/+-]{2,50})",
            r"hiring\s+([A-Za-z0-9&\.\s/+-]{2,50})"
        ]
        for pattern in patterns:
            match = re.search(pattern, title, re.I)
            if not match:
                match = re.search(pattern, body[:1000], re.I)
            if match:
                return match.group(1).strip().strip(" -:,")
                
        # 2. Check if the searched fallback_position is in the title/body
        if fallback_position.lower() in lowered_title or fallback_position.lower() in lowered_body[:500]:
            return fallback_position
            
        # 3. Clean title if it contains hiring tags
        clean_title = re.sub(r'\[.*?\]|\(.*?\)', '', title).strip()
        if clean_title and len(clean_title) > 5 and len(clean_title) < 100:
            return clean_title
            
        return title[:120]

    def _infer_location(self, text: str) -> str:
        lowered = text.lower()
        for location in self.config.get("search", {}).get("locations_indonesia", []):
            if location.lower() in lowered:
                return location
        return "Remote" if "remote" in lowered else "International"

    def _infer_work_type(self, text: str) -> str:
        lowered = text.lower()
        if "remote" in lowered or "work from anywhere" in lowered:
            return "remote"
        if "hybrid" in lowered:
            return "hybrid"
        return "onsite"

    def _infer_education(self, text: str) -> str:
        lowered = text.lower()
        if "s1" in lowered or "bachelor" in lowered or "sarjana" in lowered:
            return "S1"
        if "d3" in lowered or "diploma" in lowered:
            return "D3"
        if "sma" in lowered or "smk" in lowered:
            return "SMA"
        return "Not specified"

    def _dedupe(self, jobs: List[JobListing]) -> List[JobListing]:
        seen = set()
        deduped = []
        for job in jobs:
            key = job.link.lower()
            if key and key not in seen:
                seen.add(key)
                deduped.append(job)
        return deduped

