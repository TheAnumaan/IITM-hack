"""
Web Scrapers Module

Production-ready web scrapers with:
- Rate limiting and polite crawling
- Robots.txt respect
- Content extraction
- JavaScript rendering support
- Multiple output formats
"""

from .base import (
    WebScraper,
    ScrapedContent,
    RobotsChecker,
    ContentExtractor,
)

from .article import (
    ArticleScraper,
    NewsArticleExtractor,
)

from .general import (
    GeneralWebScraper,
    SitemapParser,
)

from .structured import (
    TableScraper,
    ListScraper,
    JSONLDExtractor,
)

__all__ = [
    # Base
    'WebScraper',
    'ScrapedContent',
    'RobotsChecker',
    'ContentExtractor',
    
    # Article
    'ArticleScraper',
    'NewsArticleExtractor',
    
    # General
    'GeneralWebScraper',
    'SitemapParser',
    
    # Structured
    'TableScraper',
    'ListScraper',
    'JSONLDExtractor',
]
