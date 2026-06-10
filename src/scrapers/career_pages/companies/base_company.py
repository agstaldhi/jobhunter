import httpx
from typing import List
from src.scrapers.base import JobListing

class BaseCompanyScraper:
    """Base class for company-specific career page scrapers."""
    
    def __init__(self, parent):
        self.parent = parent
        self.config = parent.config
        
    async def scrape(
        self,
        page,
        client: httpx.AsyncClient,
        company_name: str,
        urls: List[str],
        keywords: List[str]
    ) -> List[JobListing]:
        """Scrape jobs for the given company from its URLs.
        
        Must be overridden by subclasses.
        """
        raise NotImplementedError
