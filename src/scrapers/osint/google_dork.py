import datetime
from typing import List
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper, JobListing
from src.utils.lang_detector import detect_language
from src.utils.logger import logger


class GoogleDorkScraper(BaseScraper):
    """Runs Google-dork style queries through a public HTML search endpoint."""

    SEARCH_URL = "https://html.duckduckgo.com/html/?q={query}"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    }
    DEFAULT_DORKS = [
        'site:*.co.id/careers "{position}" apply',
        'site:*.com/karir "{position}" lamar',
        'inurl:career "{position}" Indonesia hiring',
        '"lowongan {position}" "kirim cv"',
        '"{position}" "remote" "work from anywhere"',
    ]

    def __init__(self, config: dict):
        super().__init__(config)
        settings = config.get("source_settings", {}).get("osint", {}).get("google_dork", {})
        self.dorks = settings.get("queries", self.DEFAULT_DORKS)
        self.max_positions = int(settings.get("max_positions", 6))
        self.max_results_per_query = int(settings.get("max_results_per_query", 5))

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        listings: List[JobListing] = []
        selected_keywords = keywords[: self.max_positions]

        # Split templates into global (no {position}) and position-specific
        global_queries = [t for t in self.dorks if "{position}" not in t]
        position_templates = [t for t in self.dorks if "{position}" in t]

        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=self.HEADERS) as client:
            # 1. Run global queries once
            for query in global_queries:
                logger.info(f"Google Dork OSINT (Global): searching query: {query}")
                try:
                    response = await client.get(self.SEARCH_URL.format(query=quote_plus(query)))
                    if response.status_code == 202:
                        logger.warning("Google Dork OSINT: DuckDuckGo returned 202 Ratelimit/Captcha. Search is temporarily blocked.")
                        break
                    elif response.status_code >= 400:
                        logger.warning(f"Google Dork OSINT (Global): search returned HTTP {response.status_code}")
                        continue
                    
                    raw_jobs = self._parse_results(response.text, "General Vacancy")
                    for job in raw_jobs:
                        # Fetch full page content if not Instagram
                        if "instagram.com" in job.link.lower():
                            logger.info(f"Google Dork OSINT: Instagram link detected, skipping detail fetch for {job.link}")
                            listings.append(job)
                            continue
                            
                        try:
                            logger.info(f"Google Dork OSINT: Fetching actual page content for {job.link}")
                            await self.rate_limiter.delay()
                            detail_resp = await client.get(job.link, timeout=15)
                            if detail_resp.status_code == 200:
                                detail_soup = BeautifulSoup(detail_resp.content, "html.parser")
                                # Clean up DOM before extracting text
                                for element in detail_soup(["script", "style", "nav", "footer", "header", "iframe"]):
                                    element.extract()
                                body_text = detail_soup.get_text(separator="\n").strip()
                                # Normalize whitespace
                                clean_lines = [line.strip() for line in body_text.splitlines() if line.strip()]
                                full_desc = "\n".join(clean_lines)
                                if len(full_desc) > 150:
                                    job.job_description = full_desc
                                    # Re-infer metadata from full text
                                    job.location = self._infer_location(full_desc)
                                    job.work_type = self._infer_work_type(full_desc)
                                    job.education_min = self._infer_education(full_desc)
                                    job.language = detect_language(full_desc)
                        except Exception as detail_err:
                            logger.warning(f"Google Dork OSINT: Failed fetching full content for {job.link}: {detail_err}")
                        
                        listings.append(job)
                except Exception as exc:
                    logger.warning(f"Google Dork OSINT (Global): query failed: {exc}")
                await self.rate_limiter.delay()

            # 2. Run position-specific queries
            for position in selected_keywords:
                for template in position_templates:
                    query = template.format(position=position)
                    logger.info(f"Google Dork OSINT (Position): searching query: {query}")
                    try:
                        response = await client.get(self.SEARCH_URL.format(query=quote_plus(query)))
                        if response.status_code == 202:
                            logger.warning("Google Dork OSINT: DuckDuckGo returned 202 Ratelimit/Captcha. Search is temporarily blocked.")
                            break
                        elif response.status_code >= 400:
                            logger.warning(f"Google Dork OSINT (Position): search returned HTTP {response.status_code}")
                            continue
                        
                        raw_jobs = self._parse_results(response.text, position)
                        for job in raw_jobs:
                            # Fetch full page content if not Instagram
                            if "instagram.com" in job.link.lower():
                                logger.info(f"Google Dork OSINT: Instagram link detected, skipping detail fetch for {job.link}")
                                listings.append(job)
                                continue
                                
                            try:
                                logger.info(f"Google Dork OSINT: Fetching actual page content for {job.link}")
                                await self.rate_limiter.delay()
                                detail_resp = await client.get(job.link, timeout=15)
                                if detail_resp.status_code == 200:
                                    detail_soup = BeautifulSoup(detail_resp.content, "html.parser")
                                    # Clean up DOM before extracting text
                                    for element in detail_soup(["script", "style", "nav", "footer", "header", "iframe"]):
                                        element.extract()
                                    body_text = detail_soup.get_text(separator="\n").strip()
                                    # Normalize whitespace
                                    clean_lines = [line.strip() for line in body_text.splitlines() if line.strip()]
                                    full_desc = "\n".join(clean_lines)
                                    if len(full_desc) > 150:
                                        job.job_description = full_desc
                                        # Re-infer metadata from full text
                                        job.location = self._infer_location(full_desc)
                                        job.work_type = self._infer_work_type(full_desc)
                                        job.education_min = self._infer_education(full_desc)
                                        job.language = detect_language(full_desc)
                            except Exception as detail_err:
                                logger.warning(f"Google Dork OSINT: Failed fetching full content for {job.link}: {detail_err}")
                            
                            listings.append(job)
                    except Exception as exc:
                        logger.warning(f"Google Dork OSINT (Position): query failed: {exc}")
                    await self.rate_limiter.delay()

        return self._dedupe(listings)

    def _infer_position(self, title: str, default_position: str) -> str:
        """Infers a cleaner position title from the search result title."""
        # If the default position is a specific role and it's in the title, use it
        if default_position.lower() != "general vacancy" and default_position.lower() in title.lower():
            return default_position

        # Clean search engine result title suffixes
        cleaned = title
        suffixes = [
            " - Lowongan Kerja", " - Karir", " - Careers", " - Jobs", 
            " | Loker.id", " | Indeed.com", " | Glints", " | JobStreet",
            " - Portal Karir", " - Recruitment", " | Loker", " - Loker",
            " - Instagram photos and videos", " • Instagram photos and videos",
            " - Instagram", " | Instagram"
        ]
        for suffix in suffixes:
            idx = cleaned.lower().find(suffix.lower())
            if idx != -1:
                cleaned = cleaned[:idx]

        # Clean prefix text like "Lowongan Kerja..."
        prefixes = [
            "Lowongan Kerja ", "Rekrutmen ", "Penerimaan ", "Pendaftaran "
        ]
        for prefix in prefixes:
            if cleaned.lower().startswith(prefix.lower()):
                temp = cleaned[len(prefix):]
                if len(temp) > 5:
                    cleaned = temp
                    
        # Split by typical separators
        parts = []
        if " - " in cleaned:
            parts = cleaned.split(" - ")
        elif " | " in cleaned:
            parts = cleaned.split(" | ")
        elif " : " in cleaned:
            parts = cleaned.split(" : ")

        if parts:
            if default_position.lower() != "general vacancy":
                for part in parts:
                    if default_position.lower() in part.lower():
                        return part.strip()
            first_part = parts[0].strip()
            if len(first_part) > 5:
                return first_part
                
        return cleaned.strip()

    def _normalize_url(self, link: str) -> str:
        if not link:
            return ""
        # 1. Decode DuckDuckGo outbound redirect links to the direct target URL
        if "uddg=" in link:
            from urllib.parse import urlparse, parse_qs, unquote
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
        soup = BeautifulSoup(html, "lxml")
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

            inferred_pos = self._infer_position(title, position)

            jobs.append(
                JobListing(
                    company=self._infer_company(title, link),
                    position=inferred_pos,
                    link=link,
                    source_platform="OSINT: Google Dork",
                    location=self._infer_location(description),
                    work_type=self._infer_work_type(description),
                    education_min=self._infer_education(description),
                    job_description=f"Search result title: {title}\nSnippet: {description}\nLink: {link}",
                    language=self._infer_language(description),
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs

    def _infer_company(self, title: str, link: str) -> str:
        # Extract Instagram username as the company name if applicable
        if "instagram.com" in link.lower():
            parts = [p for p in link.split("/") if p]
            if len(parts) > 2:
                username = parts[2]
                if username.lower() not in ["p", "reels", "stories", "tv", "explore"]:
                    return f"Instagram: @{username}"
            return "Instagram Post"

        host = link.split("/")[2] if "://" in link and len(link.split("/")) > 2 else "Unknown Company"
        clean_host = host.replace("www.", "").split(".")[0]
        return clean_host.replace("-", " ").title() or title[:60]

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

    def _infer_language(self, text: str) -> str:
        lowered = text.lower()
        return "en" if any(word in lowered for word in ("hiring", "apply", "requirements")) else "id"

    def _dedupe(self, jobs: List[JobListing]) -> List[JobListing]:
        seen = set()
        deduped = []
        for job in jobs:
            key = job.link.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(job)
        return deduped

