from typing import List
from src.scrapers.platforms.karir_com import KarirComScraper
from src.scrapers.base import JobListing
from src.utils.logger import logger


class JobsIdScraper(KarirComScraper):
    """Scraper for Jobs.id — delegates to KarirComScraper.

    Jobs.id has been acquired by Karir.com and now redirects all traffic to
    karir.com. This class inherits all scraping logic from KarirComScraper but
    overrides the ``source_platform`` field on returned listings so that results
    are attributed to 'Jobs.id' instead of 'Karir.com'.
    """

    async def scrape(self, keywords: List[str]) -> List[JobListing]:
        """Runs KarirComScraper logic and re-labels listings as Jobs.id."""
        logger.info("Jobs.id: Delegating to KarirComScraper (Jobs.id → karir.com redirect)...")
        raw_listings = await super().scrape(keywords)

        # Re-label platform source
        for listing in raw_listings:
            listing.source_platform = "Jobs.id"

        logger.info(f"Jobs.id: Re-labeled {len(raw_listings)} listing(s) as 'Jobs.id'.")
        return raw_listings
