"""
Article Scraper

Specialized scraper for news articles and blog posts.
Extracts clean article content, author, date, etc.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging

from .base import WebScraper, ScrapedContent, ContentExtractor

logger = logging.getLogger(__name__)


@dataclass
class ArticleData:
    """Extracted article data."""
    url: str
    title: str
    content: str
    author: Optional[str] = None
    published_date: Optional[datetime] = None
    modified_date: Optional[datetime] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    site_name: Optional[str] = None
    language: Optional[str] = None
    word_count: int = 0
    read_time_minutes: int = 0
    tags: List[str] = None
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.content:
            self.word_count = len(self.content.split())
            self.read_time_minutes = max(1, self.word_count // 200)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "content": self.content,
            "author": self.author,
            "published_date": self.published_date.isoformat() if self.published_date else None,
            "modified_date": self.modified_date.isoformat() if self.modified_date else None,
            "description": self.description,
            "image_url": self.image_url,
            "site_name": self.site_name,
            "language": self.language,
            "word_count": self.word_count,
            "read_time_minutes": self.read_time_minutes,
            "tags": self.tags,
        }


class NewsArticleExtractor:
    """
    Extract structured data from news articles.
    Uses multiple heuristics and fallbacks.
    """
    
    # Date patterns for parsing
    DATE_PATTERNS = [
        r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',  # ISO format
        r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
        r'\d{2}/\d{2}/\d{4}',  # MM/DD/YYYY
        r'\w+ \d{1,2}, \d{4}',  # Month DD, YYYY
    ]
    
    def __init__(self, content_extractor: Optional[ContentExtractor] = None):
        self.content_extractor = content_extractor or ContentExtractor()
    
    def extract_author(self, html: str) -> Optional[str]:
        """Extract article author."""
        patterns = [
            r'<meta[^>]+name=["\']author["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+property=["\']article:author["\'][^>]+content=["\']([^"\']+)["\']',
            r'<span[^>]+class=["\'][^"\']*author[^"\']*["\'][^>]*>([^<]+)</span>',
            r'<a[^>]+rel=["\']author["\'][^>]*>([^<]+)</a>',
            r'by\s+([A-Z][a-z]+\s+[A-Z][a-z]+)',  # "by John Smith"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                author = match.group(1).strip()
                # Clean up
                author = re.sub(r'<[^>]+>', '', author)
                if len(author) > 2 and len(author) < 100:
                    return author
        
        return None
    
    def extract_date(self, html: str) -> Optional[datetime]:
        """Extract article publication date."""
        patterns = [
            r'<meta[^>]+property=["\']article:published_time["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+name=["\']pubdate["\'][^>]+content=["\']([^"\']+)["\']',
            r'<time[^>]+datetime=["\']([^"\']+)["\']',
            r'"datePublished"\s*:\s*"([^"]+)"',  # JSON-LD
            r'"published"\s*:\s*"([^"]+)"',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                date_str = match.group(1).strip()
                parsed = self._parse_date(date_str)
                if parsed:
                    return parsed
        
        return None
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string to datetime."""
        formats = [
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d",
            "%B %d, %Y",
            "%b %d, %Y",
            "%d %B %Y",
            "%m/%d/%Y",
        ]
        
        # Clean the date string
        date_str = date_str.replace("+00:00", "Z")
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str[:len(fmt)+5], fmt)
            except ValueError:
                continue
        
        return None
    
    def extract_tags(self, html: str) -> List[str]:
        """Extract article tags/keywords."""
        tags = []
        
        # Meta keywords
        match = re.search(
            r'<meta[^>]+name=["\']keywords["\'][^>]+content=["\']([^"\']+)["\']',
            html, re.IGNORECASE
        )
        if match:
            keywords = match.group(1).split(',')
            tags.extend([k.strip() for k in keywords if k.strip()])
        
        # Article tags
        tag_pattern = re.compile(
            r'<a[^>]+href=["\'][^"\']*/(tag|category|topic)/([^"\']+)["\'][^>]*>',
            re.IGNORECASE
        )
        for match in tag_pattern.finditer(html):
            tag = match.group(2).replace('-', ' ').replace('_', ' ')
            if tag and tag not in tags:
                tags.append(tag)
        
        return tags[:10]  # Limit to 10 tags
    
    def extract_article(self, html: str, url: str) -> ArticleData:
        """Extract complete article data from HTML."""
        metadata = self.content_extractor.extract_metadata(html)
        
        return ArticleData(
            url=url,
            title=self.content_extractor.extract_title(html),
            content=self.content_extractor.extract_main_content(html),
            author=self.extract_author(html),
            published_date=self.extract_date(html),
            description=metadata.get('description') or metadata.get('og_description'),
            image_url=metadata.get('og_image'),
            site_name=self._extract_site_name(html),
            language=self._extract_language(html),
            tags=self.extract_tags(html),
        )
    
    def _extract_site_name(self, html: str) -> Optional[str]:
        """Extract site name."""
        match = re.search(
            r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)["\']',
            html, re.IGNORECASE
        )
        return match.group(1).strip() if match else None
    
    def _extract_language(self, html: str) -> Optional[str]:
        """Extract page language."""
        match = re.search(r'<html[^>]+lang=["\']([^"\']+)["\']', html, re.IGNORECASE)
        if match:
            return match.group(1).split('-')[0]  # "en-US" -> "en"
        return None


class ArticleScraper(WebScraper):
    """
    Scraper specialized for news articles and blog posts.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.article_extractor = NewsArticleExtractor(self.content_extractor)
    
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape article from URL."""
        html, status_code = await self.fetch_html(url)
        
        article = self.article_extractor.extract_article(html, url)
        
        return ScrapedContent(
            url=url,
            title=article.title,
            content=article.content,
            html=html if kwargs.get('include_html') else None,
            text=article.content,
            metadata={
                "author": article.author,
                "published_date": article.published_date.isoformat() if article.published_date else None,
                "description": article.description,
                "image_url": article.image_url,
                "site_name": article.site_name,
                "language": article.language,
                "word_count": article.word_count,
                "read_time_minutes": article.read_time_minutes,
                "tags": article.tags,
            },
            links=self.content_extractor.extract_links(html, url),
            images=self.content_extractor.extract_images(html, url),
            status_code=status_code,
        )
    
    async def scrape_article(self, url: str) -> ArticleData:
        """Scrape and return structured article data."""
        html, _ = await self.fetch_html(url)
        return self.article_extractor.extract_article(html, url)
    
    async def scrape_multiple_articles(
        self,
        urls: List[str],
        max_concurrent: int = 3,
    ) -> List[ArticleData]:
        """Scrape multiple articles."""
        scraped = await self.scrape_multiple(urls, max_concurrent=max_concurrent)
        
        articles = []
        for content in scraped:
            articles.append(ArticleData(
                url=content.url,
                title=content.title,
                content=content.content,
                author=content.metadata.get("author"),
                published_date=datetime.fromisoformat(content.metadata["published_date"]) if content.metadata.get("published_date") else None,
                description=content.metadata.get("description"),
                image_url=content.metadata.get("image_url"),
                site_name=content.metadata.get("site_name"),
                language=content.metadata.get("language"),
                tags=content.metadata.get("tags", []),
            ))
        
        return articles
