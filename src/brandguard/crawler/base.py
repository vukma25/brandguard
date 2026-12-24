from abc import ABC, abstractmethod

from brandguard.core.schemas import CrawlResult


class CrawlerAdapter(ABC):
    @abstractmethod
    def scrape(self, domain: str, url: str) -> CrawlResult:
        raise NotImplementedError
