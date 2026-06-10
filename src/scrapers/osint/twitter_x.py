import datetime
import re
from typing import List
from urllib.parse import quote_plus, urlparse, parse_qs, unquote

import httpx
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class TwitterXScraper(BaseScraper):
    """Finds job posts on Twitter/X using public search engine dorks."""

    SEARCH_URL = "https://html.duckduckgo.com/html/?q={query}"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }

    def __init__(self, config: dict):
        super().__init__(config)
        settings = config.get("source_settings", {}).get("osint", {}).get("twitter_x", {})
        self.max_positions = int(settings.get("max_positions", 6))
        self.max_results_per_query = int(settings.get("max_results_per_query", 5))

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        listings: List[JobListing] = []
        selected_keywords = keywords[: self.max_positions]

        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=self.HEADERS) as client:
            for position in selected_keywords:
                query = f'site:x.com OR site:twitter.com "{position}" (hiring OR lowongan OR loker OR "kirim cv")'
                logger.info(f"Twitter/X OSINT: searching query for {position}")
                try:
                    response = await client.get(self.SEARCH_URL.format(query=quote_plus(query)))
                    if response.status_code == 202:
                        logger.warning("Twitter/X OSINT: DuckDuckGo returned 202 Ratelimit/Captcha. Search is temporarily blocked.")
                        break # Break early since the IP is rate-limited
                    elif response.status_code >= 400:
                        logger.warning(f"Twitter/X OSINT: DuckDuckGo search returned HTTP {response.status_code}")
                        continue
                    
                    parsed_jobs = self._parse_results(response.text, position)
                    listings.extend(parsed_jobs)
                except Exception as exc:
                    logger.warning(f"Twitter/X OSINT: query failed for {position}: {exc}")
                await self.rate_limiter.delay()

        return self._dedupe(listings)

    def _normalize_url(self, link: str) -> str:
        if not link:
            return ""
        # 1. Decode DuckDuckGo outbound redirect links to the direct target URL
        if "uddg=" in link:
            parsed_url = urlparse(link)
            query_params = parse_qs(parsed_url.query)
            if "uddg" in query_params:
                link = unquote(query_params["uddg"][0])
        # 2. Add protocol if it starts with //
        if link.startswith("//"):
            link = "https:" + link
        # 3. Ensure it starts with http/https
        if not link.startswith("http"):
            return ""
        return link

    def _parse_results(self, html: str, position: str) -> List[JobListing]:
        soup = BeautifulSoup(html, "html.parser")
        jobs = []
        for result in soup.select(".result")[: self.max_results_per_query]:
            anchor = result.select_one("a.result__a")
            snippet = result.select_one(".result__snippet")
            if not anchor:
                continue

            title = anchor.get_text(" ", strip=True)
            raw_link = anchor.get("href", "")
            link = self._normalize_url(raw_link)
            if not link:
                continue

            description = snippet.get_text(" ", strip=True) if snippet else title

            inferred_company = self._infer_company(title, link)
            inferred_position = self._infer_position(title, position)

            jobs.append(
                JobListing(
                    company=inferred_company,
                    position=inferred_position,
                    link=link,
                    source_platform="OSINT: Twitter/X",
                    location=self._infer_location(description),
                    work_type=self._infer_work_type(description),
                    education_min=self._infer_education(description),
                    job_description=f"Tweet Title: {title}\nTweet Content: {description}\nLink: {link}",
                    language=detect_language(description or title),
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs

    def _infer_company(self, title: str, link: str) -> str:
        # Title is often: "Username (@handle) on Twitter: "tweet content..."" or "Username (@handle) on X: ..."
        match = re.match(r"^(.+?)\s*\((@\w+)\)\s+on\s+(?:Twitter|X)", title)
        if match:
            return f"X: {match.group(1).strip()} ({match.group(2)})"
        
        # Try "Name on Twitter" or "Name on X"
        match = re.match(r"^(.+?)\s+on\s+(?:Twitter|X)", title)
        if match:
            return f"X: {match.group(1).strip()}"

        # Extract handle from link if link is like: https://twitter.com/handle/status/12345
        parts = [p for p in link.split("/") if p]
        if len(parts) > 2 and parts[1].lower() in ["twitter.com", "x.com"]:
            username = parts[2]
            return f"X: @{username}"
            
        return "X User"

    def _infer_position(self, title: str, default_position: str) -> str:
        tweet_text = ""
        if ": " in title:
            tweet_text = title.split(": ", 1)[1]
        
        lowered_default = default_position.lower()
        if lowered_default in tweet_text.lower() or lowered_default in title.lower():
            return default_position
            
        cleaned = title
        if ": " in title:
            cleaned = title.split(": ", 1)[1]
        cleaned = cleaned.strip('"\' ')
        
        if len(cleaned) > 5 and len(cleaned) < 100:
            return cleaned
            
        return default_position

    def _infer_location(self, text: str) -> str:
        lowered = text.lower()
        for location in self.config.get("search", {}).get("locations_indonesia", []):
            if location.lower() in lowered:
                return location
        return "Remote" if "remote" in lowered else "Indonesia"

    def _infer_work_type(self, text: str) -> str:
        lowered = text.lower()
        if "remote" in lowered or "wfh" in lowered:
            return "remote"
        if "hybrid" in lowered:
            return "hybrid"
        return "onsite"

    def _infer_education(self, text: str) -> str:
        lowered = text.lower()
        if "s1" in lowered or "sarjana" in lowered or "bachelor" in lowered:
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
            if key not in seen:
                seen.add(key)
                deduped.append(job)
        return deduped
