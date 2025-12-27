"""
Base Web Scraper Classes

Provides core scraping functionality:
- Polite crawling with rate limiting
- Robots.txt compliance
- Content extraction utilities
- Error handling and retries
"""

import asyncio
import aiohttp
import hashlib
import re
import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import threading

logger = logging.getLogger(__name__)


@dataclass
class ScrapedContent:
    """Standardized scraped content format."""
    url: str
    title: str
    content: str
    html: Optional[str] = None
    text: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    links: List[str] = field(default_factory=list)
    images: List[str] = field(default_factory=list)
    scraped_at: datetime = field(default_factory=datetime.now)
    status_code: int = 200
    content_type: Optional[str] = None
    content_length: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "content": self.content,
            "text": self.text,
            "metadata": self.metadata,
            "links": self.links[:50],  # Limit links
            "images": self.images[:20],  # Limit images
            "scraped_at": self.scraped_at.isoformat(),
            "status_code": self.status_code,
            "content_type": self.content_type,
            "content_length": self.content_length,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text suitable for belief extraction."""
        return f"[{self.url}] {self.title}: {self.content[:1000]}"


class RobotsChecker:
    """
    Robots.txt compliance checker with caching.
    """
    
    def __init__(self, cache_ttl: int = 3600):
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, Tuple[RobotFileParser, float]] = {}
        self._lock = threading.Lock()
    
    def _get_robots_url(self, url: str) -> str:
        """Get robots.txt URL for a given URL."""
        parsed = urlparse(url)
        return f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    
    async def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        """Check if URL can be fetched according to robots.txt."""
        robots_url = self._get_robots_url(url)
        
        # Check cache
        with self._lock:
            if robots_url in self._cache:
                parser, cached_at = self._cache[robots_url]
                if time.time() - cached_at < self.cache_ttl:
                    return parser.can_fetch(user_agent, url)
        
        # Fetch robots.txt
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    robots_url,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status == 200:
                        content = await response.text()
                        parser = RobotFileParser()
                        parser.parse(content.split("\n"))
                    else:
                        # No robots.txt or error - allow all
                        parser = RobotFileParser()
                        parser.allow_all = True
                    
                    with self._lock:
                        self._cache[robots_url] = (parser, time.time())
                    
                    return parser.can_fetch(user_agent, url)
        
        except Exception as e:
            logger.warning(f"Failed to fetch robots.txt for {robots_url}: {e}")
            return True  # Allow on error
    
    def get_crawl_delay(self, url: str, user_agent: str = "*") -> Optional[float]:
        """Get crawl delay from robots.txt."""
        robots_url = self._get_robots_url(url)
        
        with self._lock:
            if robots_url in self._cache:
                parser, _ = self._cache[robots_url]
                delay = parser.crawl_delay(user_agent)
                return delay
        
        return None


class ContentExtractor:
    """
    Extract clean content from HTML.
    Uses heuristics to identify main content.
    """
    
    # Tags to remove completely
    REMOVE_TAGS = {
        'script', 'style', 'noscript', 'iframe', 'object', 'embed',
        'applet', 'noframes', 'nav', 'footer', 'header', 'aside',
        'form', 'button', 'input', 'select', 'textarea',
    }
    
    # Tags that typically contain main content
    CONTENT_TAGS = {
        'article', 'main', 'section', 'div', 'p', 'span',
    }
    
    # Attributes that indicate main content
    CONTENT_INDICATORS = [
        'article', 'content', 'main', 'body', 'post', 'entry',
        'text', 'story', 'news',
    ]
    
    # Attributes that indicate non-content
    NON_CONTENT_INDICATORS = [
        'sidebar', 'nav', 'menu', 'footer', 'header', 'comment',
        'ad', 'advertisement', 'social', 'share', 'related',
    ]
    
    def __init__(self):
        self._tag_pattern = re.compile(r'<[^>]+>')
        self._whitespace_pattern = re.compile(r'\s+')
    
    def extract_text(self, html: str) -> str:
        """Extract plain text from HTML."""
        # Remove script and style content
        text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove HTML comments
        text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)
        
        # Add newlines before block elements
        text = re.sub(r'<(p|div|br|h[1-6]|li|tr)[^>]*>', '\n', text, flags=re.IGNORECASE)
        
        # Remove remaining tags
        text = self._tag_pattern.sub('', text)
        
        # Normalize whitespace
        text = self._whitespace_pattern.sub(' ', text)
        
        # Clean up lines
        lines = [line.strip() for line in text.split('\n')]
        text = '\n'.join(line for line in lines if line)
        
        return text.strip()
    
    def extract_title(self, html: str) -> str:
        """Extract page title from HTML."""
        # Try og:title first
        og_match = re.search(
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
            html, re.IGNORECASE
        )
        if og_match:
            return og_match.group(1).strip()
        
        # Try title tag
        title_match = re.search(r'<title[^>]*>([^<]+)</title>', html, re.IGNORECASE)
        if title_match:
            return title_match.group(1).strip()
        
        # Try h1
        h1_match = re.search(r'<h1[^>]*>([^<]+)</h1>', html, re.IGNORECASE)
        if h1_match:
            return self.extract_text(h1_match.group(1)).strip()
        
        return ""
    
    def extract_metadata(self, html: str) -> Dict[str, str]:
        """Extract metadata from HTML."""
        metadata = {}
        
        # Extract meta tags
        meta_patterns = [
            (r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', 'description'),
            (r'<meta[^>]+name=["\']keywords["\'][^>]+content=["\']([^"\']+)["\']', 'keywords'),
            (r'<meta[^>]+name=["\']author["\'][^>]+content=["\']([^"\']+)["\']', 'author'),
            (r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']', 'og_description'),
            (r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', 'og_image'),
            (r'<meta[^>]+property=["\']og:type["\'][^>]+content=["\']([^"\']+)["\']', 'og_type'),
            (r'<meta[^>]+property=["\']article:published_time["\'][^>]+content=["\']([^"\']+)["\']', 'published_time'),
            (r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']', 'canonical'),
        ]
        
        for pattern, key in meta_patterns:
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                metadata[key] = match.group(1).strip()
        
        return metadata
    
    def extract_links(self, html: str, base_url: str) -> List[str]:
        """Extract all links from HTML."""
        links = []
        
        link_pattern = re.compile(r'<a[^>]+href=["\']([^"\']+)["\']', re.IGNORECASE)
        
        for match in link_pattern.finditer(html):
            href = match.group(1).strip()
            
            # Skip anchors, javascript, mailto
            if href.startswith('#') or href.startswith('javascript:') or href.startswith('mailto:'):
                continue
            
            # Resolve relative URLs
            full_url = urljoin(base_url, href)
            links.append(full_url)
        
        return list(set(links))  # Deduplicate
    
    def extract_images(self, html: str, base_url: str) -> List[str]:
        """Extract all image URLs from HTML."""
        images = []
        
        img_pattern = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
        
        for match in img_pattern.finditer(html):
            src = match.group(1).strip()
            
            # Skip data URLs
            if src.startswith('data:'):
                continue
            
            # Resolve relative URLs
            full_url = urljoin(base_url, src)
            images.append(full_url)
        
        return list(set(images))
    
    def extract_main_content(self, html: str) -> str:
        """
        Extract main article content using heuristics.
        """
        # Try to find article or main tags
        article_pattern = re.compile(
            r'<(article|main)[^>]*>(.*?)</\1>',
            re.DOTALL | re.IGNORECASE
        )
        match = article_pattern.search(html)
        if match:
            return self.extract_text(match.group(2))
        
        # Try to find content by class/id
        for indicator in self.CONTENT_INDICATORS:
            pattern = re.compile(
                rf'<div[^>]+(class|id)=["\'][^"\']*{indicator}[^"\']*["\'][^>]*>(.*?)</div>',
                re.DOTALL | re.IGNORECASE
            )
            match = pattern.search(html)
            if match:
                content = self.extract_text(match.group(2))
                if len(content) > 200:  # Minimum content length
                    return content
        
        # Fallback to body text
        body_pattern = re.compile(r'<body[^>]*>(.*?)</body>', re.DOTALL | re.IGNORECASE)
        match = body_pattern.search(html)
        if match:
            return self.extract_text(match.group(1))
        
        return self.extract_text(html)


class WebScraper(ABC):
    """
    Abstract base class for web scrapers.
    
    Provides:
    - Rate limiting
    - Robots.txt compliance
    - Error handling and retries
    - Content extraction
    """
    
    def __init__(
        self,
        user_agent: str = "AgenticCopilot/1.0 (Research Bot)",
        rate_limit: float = 1.0,
        respect_robots: bool = True,
        timeout: int = 30,
        max_retries: int = 3,
    ):
        self.user_agent = user_agent
        self.rate_limit = rate_limit
        self.respect_robots = respect_robots
        self.timeout = timeout
        self.max_retries = max_retries
        
        self.robots_checker = RobotsChecker() if respect_robots else None
        self.content_extractor = ContentExtractor()
        
        # Rate limiting
        self._last_request_time: Dict[str, float] = {}
        self._lock = threading.Lock()
        
        # Metrics
        self._request_count = 0
        self._error_count = 0
    
    def _get_domain(self, url: str) -> str:
        """Extract domain from URL."""
        return urlparse(url).netloc
    
    async def _wait_for_rate_limit(self, url: str) -> None:
        """Wait if needed to respect rate limit."""
        domain = self._get_domain(url)
        min_interval = 1.0 / self.rate_limit
        
        with self._lock:
            last_time = self._last_request_time.get(domain, 0)
            elapsed = time.time() - last_time
            
            if elapsed < min_interval:
                await asyncio.sleep(min_interval - elapsed)
            
            self._last_request_time[domain] = time.time()
    
    async def _can_scrape(self, url: str) -> bool:
        """Check if URL can be scraped."""
        if self.robots_checker:
            return await self.robots_checker.can_fetch(url, self.user_agent)
        return True
    
    async def fetch_html(self, url: str) -> Tuple[str, int]:
        """
        Fetch raw HTML from URL.
        Returns (html, status_code).
        """
        # Check robots.txt
        if not await self._can_scrape(url):
            logger.warning(f"Blocked by robots.txt: {url}")
            raise PermissionError(f"URL blocked by robots.txt: {url}")
        
        # Rate limiting
        await self._wait_for_rate_limit(url)
        
        # Make request
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }
        
        self._request_count += 1
        
        for attempt in range(self.max_retries):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        url,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=self.timeout),
                        allow_redirects=True,
                    ) as response:
                        html = await response.text()
                        return html, response.status
            
            except asyncio.TimeoutError:
                logger.warning(f"Timeout on attempt {attempt + 1} for {url}")
                if attempt == self.max_retries - 1:
                    self._error_count += 1
                    raise
            
            except aiohttp.ClientError as e:
                logger.warning(f"Client error on attempt {attempt + 1} for {url}: {e}")
                if attempt == self.max_retries - 1:
                    self._error_count += 1
                    raise
            
            # Wait before retry
            await asyncio.sleep(2 ** attempt)
        
        raise RuntimeError(f"Failed to fetch {url} after {self.max_retries} attempts")
    
    @abstractmethod
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape content from URL. Must be implemented by subclasses."""
        pass
    
    async def scrape_multiple(
        self,
        urls: List[str],
        max_concurrent: int = 5,
        **kwargs
    ) -> List[ScrapedContent]:
        """Scrape multiple URLs with concurrency limit."""
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def scrape_with_semaphore(url: str) -> Optional[ScrapedContent]:
            async with semaphore:
                try:
                    return await self.scrape(url, **kwargs)
                except Exception as e:
                    logger.error(f"Failed to scrape {url}: {e}")
                    return None
        
        tasks = [scrape_with_semaphore(url) for url in urls]
        results = await asyncio.gather(*tasks)
        
        return [r for r in results if r is not None]
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get scraper metrics."""
        return {
            "request_count": self._request_count,
            "error_count": self._error_count,
            "error_rate": self._error_count / max(1, self._request_count),
        }
