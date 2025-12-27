"""
General Web Scraper

General-purpose web scraper for any website.
Includes sitemap parsing for discovery.
"""

import asyncio
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse
from dataclasses import dataclass
import logging

from .base import WebScraper, ScrapedContent

logger = logging.getLogger(__name__)


@dataclass
class SitemapEntry:
    """Entry from a sitemap."""
    url: str
    lastmod: Optional[datetime] = None
    changefreq: Optional[str] = None
    priority: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "lastmod": self.lastmod.isoformat() if self.lastmod else None,
            "changefreq": self.changefreq,
            "priority": self.priority,
        }


class SitemapParser:
    """
    Parse XML sitemaps and sitemap indexes.
    """
    
    SITEMAP_NS = {
        'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9',
    }
    
    def __init__(self, scraper: Optional[WebScraper] = None):
        self.scraper = scraper or GeneralWebScraper()
    
    async def parse(self, sitemap_url: str) -> List[SitemapEntry]:
        """Parse a sitemap or sitemap index."""
        try:
            content, status = await self.scraper.fetch_html(sitemap_url)
            
            if status != 200:
                logger.warning(f"Failed to fetch sitemap: {sitemap_url} (status {status})")
                return []
            
            # Try to parse as XML
            try:
                root = ET.fromstring(content)
            except ET.ParseError:
                logger.warning(f"Invalid XML in sitemap: {sitemap_url}")
                return []
            
            # Check if it's a sitemap index
            if 'sitemapindex' in root.tag.lower():
                return await self._parse_sitemap_index(root, sitemap_url)
            else:
                return self._parse_urlset(root)
        
        except Exception as e:
            logger.error(f"Error parsing sitemap {sitemap_url}: {e}")
            return []
    
    async def _parse_sitemap_index(
        self,
        root: ET.Element,
        base_url: str,
    ) -> List[SitemapEntry]:
        """Parse a sitemap index and fetch all referenced sitemaps."""
        entries = []
        
        # Find all sitemap references
        sitemap_urls = []
        for sitemap in root.findall('.//sm:sitemap/sm:loc', self.SITEMAP_NS):
            if sitemap.text:
                sitemap_urls.append(sitemap.text.strip())
        
        # Also try without namespace
        for sitemap in root.findall('.//sitemap/loc'):
            if sitemap.text:
                sitemap_urls.append(sitemap.text.strip())
        
        # Fetch each sitemap
        for url in sitemap_urls[:20]:  # Limit to 20 sitemaps
            sub_entries = await self.parse(url)
            entries.extend(sub_entries)
        
        return entries
    
    def _parse_urlset(self, root: ET.Element) -> List[SitemapEntry]:
        """Parse a urlset sitemap."""
        entries = []
        
        # Try with namespace
        for url_elem in root.findall('.//sm:url', self.SITEMAP_NS):
            entry = self._parse_url_element(url_elem, self.SITEMAP_NS, 'sm:')
            if entry:
                entries.append(entry)
        
        # Try without namespace
        for url_elem in root.findall('.//url'):
            entry = self._parse_url_element(url_elem, {}, '')
            if entry:
                entries.append(entry)
        
        return entries
    
    def _parse_url_element(
        self,
        elem: ET.Element,
        ns: Dict,
        prefix: str,
    ) -> Optional[SitemapEntry]:
        """Parse a single URL element."""
        loc = elem.find(f'{prefix}loc', ns)
        if loc is None or not loc.text:
            loc = elem.find('loc')
            if loc is None or not loc.text:
                return None
        
        url = loc.text.strip()
        
        # Parse optional fields
        lastmod = None
        lastmod_elem = elem.find(f'{prefix}lastmod', ns) or elem.find('lastmod')
        if lastmod_elem is not None and lastmod_elem.text:
            try:
                lastmod = datetime.fromisoformat(
                    lastmod_elem.text.strip().replace('Z', '+00:00')
                )
            except:
                pass
        
        changefreq = None
        changefreq_elem = elem.find(f'{prefix}changefreq', ns) or elem.find('changefreq')
        if changefreq_elem is not None and changefreq_elem.text:
            changefreq = changefreq_elem.text.strip()
        
        priority = None
        priority_elem = elem.find(f'{prefix}priority', ns) or elem.find('priority')
        if priority_elem is not None and priority_elem.text:
            try:
                priority = float(priority_elem.text.strip())
            except:
                pass
        
        return SitemapEntry(
            url=url,
            lastmod=lastmod,
            changefreq=changefreq,
            priority=priority,
        )
    
    async def discover_urls(
        self,
        base_url: str,
        max_urls: int = 1000,
    ) -> List[str]:
        """
        Discover URLs from a website using sitemap.
        Falls back to robots.txt sitemap references.
        """
        parsed = urlparse(base_url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        
        # Try common sitemap locations
        sitemap_urls = [
            f"{base}/sitemap.xml",
            f"{base}/sitemap_index.xml",
            f"{base}/sitemap/sitemap.xml",
        ]
        
        # Check robots.txt for sitemap
        try:
            robots_content, _ = await self.scraper.fetch_html(f"{base}/robots.txt")
            for line in robots_content.split('\n'):
                if line.lower().startswith('sitemap:'):
                    url = line.split(':', 1)[1].strip()
                    if url not in sitemap_urls:
                        sitemap_urls.insert(0, url)
        except:
            pass
        
        # Try each sitemap
        all_entries = []
        for sitemap_url in sitemap_urls:
            entries = await self.parse(sitemap_url)
            if entries:
                all_entries.extend(entries)
                if len(all_entries) >= max_urls:
                    break
        
        return [e.url for e in all_entries[:max_urls]]


class GeneralWebScraper(WebScraper):
    """
    General-purpose web scraper.
    Can scrape any web page and extract content.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.sitemap_parser = SitemapParser(self)
    
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape content from any URL."""
        html, status_code = await self.fetch_html(url)
        
        title = self.content_extractor.extract_title(html)
        text = self.content_extractor.extract_text(html)
        content = self.content_extractor.extract_main_content(html)
        metadata = self.content_extractor.extract_metadata(html)
        links = self.content_extractor.extract_links(html, url)
        images = self.content_extractor.extract_images(html, url)
        
        return ScrapedContent(
            url=url,
            title=title,
            content=content,
            html=html if kwargs.get('include_html') else None,
            text=text,
            metadata=metadata,
            links=links,
            images=images,
            status_code=status_code,
            content_length=len(html),
        )
    
    async def crawl(
        self,
        start_url: str,
        max_pages: int = 50,
        max_depth: int = 3,
        same_domain_only: bool = True,
        url_pattern: Optional[str] = None,
    ) -> List[ScrapedContent]:
        """
        Crawl a website starting from a URL.
        
        Args:
            start_url: Starting URL
            max_pages: Maximum pages to crawl
            max_depth: Maximum link depth
            same_domain_only: Only follow links on same domain
            url_pattern: Regex pattern URLs must match
        """
        start_domain = urlparse(start_url).netloc
        
        visited: Set[str] = set()
        to_visit: List[tuple] = [(start_url, 0)]  # (url, depth)
        results: List[ScrapedContent] = []
        
        url_regex = re.compile(url_pattern) if url_pattern else None
        
        while to_visit and len(results) < max_pages:
            url, depth = to_visit.pop(0)
            
            # Skip if already visited
            if url in visited:
                continue
            
            # Check URL pattern
            if url_regex and not url_regex.match(url):
                continue
            
            # Check domain
            if same_domain_only:
                if urlparse(url).netloc != start_domain:
                    continue
            
            visited.add(url)
            
            try:
                content = await self.scrape(url)
                results.append(content)
                
                # Add links to queue if not at max depth
                if depth < max_depth:
                    for link in content.links:
                        if link not in visited:
                            to_visit.append((link, depth + 1))
                
                logger.info(f"Crawled {len(results)}/{max_pages}: {url}")
                
            except Exception as e:
                logger.warning(f"Failed to crawl {url}: {e}")
        
        return results
    
    async def discover_and_scrape(
        self,
        base_url: str,
        max_pages: int = 100,
        use_sitemap: bool = True,
    ) -> List[ScrapedContent]:
        """
        Discover URLs from sitemap and scrape them.
        """
        urls = []
        
        if use_sitemap:
            urls = await self.sitemap_parser.discover_urls(base_url, max_urls=max_pages)
        
        if not urls:
            # Fall back to crawling
            return await self.crawl(base_url, max_pages=max_pages)
        
        # Scrape discovered URLs
        return await self.scrape_multiple(urls[:max_pages], max_concurrent=5)
