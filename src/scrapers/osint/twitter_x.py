import datetime
from typing import List
from urllib.parse import quote_plus

from src.scrapers.base import BaseScraper, JobListing


class TwitterXScraper(BaseScraper):
    """Creates trackable X/Twitter search targets for configured job keywords."""

    def scrape_query_url(self, position: str) -> str:
        query = f'"{position}" (hiring OR lowongan OR loker OR "kirim cv")'
        return f"https://x.com/search?q={quote_plus(query)}&src=typed_query&f=live"

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        jobs: List[JobListing] = []
        for position in keywords[:10]:
            link = self.scrape_query_url(position)
            jobs.append(
                JobListing(
                    company="Twitter/X Search",
                    position=position,
                    link=link,
                    source_platform="OSINT: Twitter/X",
                    location="Indonesia",
                    work_type="onsite",
                    education_min="Not specified",
                    job_description=(
                        "Twitter/X blocks reliable unauthenticated scraping. "
                        "This entry stores a live search URL for manual review."
                    ),
                    language="id",
                    found_at=datetime.datetime.now(),
                )
            )
        return jobs
