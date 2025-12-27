"""
Search Engine Fetchers

Production-ready fetchers for web search:
- Google Custom Search API
- Bing Web Search API  
- DuckDuckGo (no API key required)
- SerpAPI (Google results)
"""

import asyncio
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging
import re

from .base import DataFetcher, FetchResult, DataSource, DataAggregator

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Standardized search result format."""
    title: str
    url: str
    snippet: str
    source: str
    position: int
    display_url: Optional[str] = None
    date_published: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "source": self.source,
            "position": self.position,
            "display_url": self.display_url,
            "date_published": self.date_published.isoformat() if self.date_published else None,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        return f"{self.title}: {self.snippet}"


class GoogleSearchFetcher(DataFetcher):
    """
    Fetcher for Google Custom Search API.
    
    Requires:
    - API Key from Google Cloud Console
    - Custom Search Engine ID (cx)
    
    Free tier: 100 queries/day
    Paid: $5 per 1000 queries
    """
    
    source_name = "google"
    data_type = DataSource.SEARCH
    BASE_URL = "https://www.googleapis.com/customsearch/v1"
    
    def __init__(self, api_key: str, search_engine_id: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.1,   # 100/day = ~0.07/min, be conservative
            cache_ttl=3600,   # 1 hour cache for search results
            **kwargs
        )
        self.search_engine_id = search_engine_id
    
    def is_configured(self) -> bool:
        return bool(self.api_key and self.search_engine_id)
    
    async def fetch(
        self,
        query: str,
        num_results: int = 10,
        start: int = 1,
        language: str = "en",
        country: str = "us",
        date_restrict: Optional[str] = None,
        site_search: Optional[str] = None,
        file_type: Optional[str] = None,
        **kwargs
    ) -> FetchResult:
        """
        Perform Google search.
        
        Args:
            query: Search query
            num_results: Number of results (max 10 per request)
            start: Starting index (1-based)
            language: Language code (e.g., 'en')
            country: Country code (e.g., 'us')
            date_restrict: d[number] for days, w[number] for weeks, m[number] for months
            site_search: Limit to specific site
            file_type: Limit to file type (pdf, doc, etc.)
        """
        params = {
            "key": self.api_key,
            "cx": self.search_engine_id,
            "q": query,
            "num": min(num_results, 10),
            "start": start,
            "lr": f"lang_{language}",
            "gl": country,
        }
        
        if date_restrict:
            params["dateRestrict"] = date_restrict
        
        if site_search:
            params["siteSearch"] = site_search
            params["siteSearchFilter"] = "i"  # Include
        
        if file_type:
            params["fileType"] = file_type
        
        result = await self._make_request(self.BASE_URL, params=params)
        
        if result.success:
            results = self._parse_results(result.data)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[r.to_dict() for r in results],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "query": query,
                    "total_results": result.data.get("searchInformation", {}).get("totalResults"),
                    "search_time": result.data.get("searchInformation", {}).get("searchTime"),
                }
            )
        
        return result
    
    def _parse_results(self, data: Dict) -> List[SearchResult]:
        """Parse Google search results."""
        results = []
        
        for i, item in enumerate(data.get("items", [])):
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("link", ""),
                snippet=item.get("snippet", ""),
                source=self.source_name,
                position=i + 1,
                display_url=item.get("displayLink"),
            ))
        
        return results
    
    async def search(self, query: str, num_results: int = 10) -> FetchResult:
        """Simple search interface."""
        return await self.fetch(query=query, num_results=num_results)


class BingSearchFetcher(DataFetcher):
    """
    Fetcher for Bing Web Search API.
    
    Requires API key from Azure Cognitive Services.
    
    Free tier: 1000 transactions/month
    Paid: Various tiers
    """
    
    source_name = "bing"
    data_type = DataSource.SEARCH
    BASE_URL = "https://api.bing.microsoft.com/v7.0/search"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.5,   # Conservative rate
            cache_ttl=3600,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        query: str,
        count: int = 10,
        offset: int = 0,
        market: str = "en-US",
        freshness: Optional[str] = None,
        **kwargs
    ) -> FetchResult:
        """
        Perform Bing search.
        
        Args:
            query: Search query
            count: Number of results (max 50)
            offset: Pagination offset
            market: Market code (e.g., 'en-US')
            freshness: Day, Week, Month
        """
        headers = {
            "Ocp-Apim-Subscription-Key": self.api_key,
        }
        
        params = {
            "q": query,
            "count": min(count, 50),
            "offset": offset,
            "mkt": market,
            "safeSearch": "Moderate",
        }
        
        if freshness:
            params["freshness"] = freshness
        
        result = await self._make_request(self.BASE_URL, headers=headers, params=params)
        
        if result.success:
            results = self._parse_results(result.data)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[r.to_dict() for r in results],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "query": query,
                    "total_estimated_matches": result.data.get("webPages", {}).get("totalEstimatedMatches"),
                }
            )
        
        return result
    
    def _parse_results(self, data: Dict) -> List[SearchResult]:
        """Parse Bing search results."""
        results = []
        
        web_pages = data.get("webPages", {}).get("value", [])
        
        for i, item in enumerate(web_pages):
            date_published = None
            if item.get("datePublished"):
                try:
                    date_published = datetime.fromisoformat(
                        item["datePublished"].replace("Z", "+00:00")
                    )
                except:
                    pass
            
            results.append(SearchResult(
                title=item.get("name", ""),
                url=item.get("url", ""),
                snippet=item.get("snippet", ""),
                source=self.source_name,
                position=i + 1,
                display_url=item.get("displayUrl"),
                date_published=date_published,
            ))
        
        return results
    
    async def search(self, query: str, count: int = 10) -> FetchResult:
        """Simple search interface."""
        return await self.fetch(query=query, count=count)


class DuckDuckGoFetcher(DataFetcher):
    """
    Fetcher for DuckDuckGo Instant Answer API.
    
    No API key required.
    Returns instant answers, not full web search results.
    For full results, use the HTML scraping endpoint.
    """
    
    source_name = "duckduckgo"
    data_type = DataSource.SEARCH
    API_URL = "https://api.duckduckgo.com/"
    HTML_URL = "https://html.duckduckgo.com/html/"
    
    def __init__(self, **kwargs):
        super().__init__(
            rate_limit=1.0,
            cache_ttl=3600,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return True  # No API key required
    
    async def fetch(
        self,
        query: str,
        use_instant: bool = False,
        num_results: int = 10,
        **kwargs
    ) -> FetchResult:
        """
        Perform DuckDuckGo search.
        
        Args:
            query: Search query
            use_instant: Use Instant Answer API (limited results)
            num_results: Number of results for HTML parsing
        """
        if use_instant:
            return await self._fetch_instant(query)
        else:
            return await self._fetch_html(query, num_results)
    
    async def _fetch_instant(self, query: str) -> FetchResult:
        """Fetch from Instant Answer API."""
        params = {
            "q": query,
            "format": "json",
            "no_html": 1,
            "skip_disambig": 1,
        }
        
        result = await self._make_request(self.API_URL, params=params)
        
        if result.success:
            data = result.data
            
            # Extract relevant information
            parsed = {
                "abstract": data.get("Abstract"),
                "abstract_source": data.get("AbstractSource"),
                "abstract_url": data.get("AbstractURL"),
                "answer": data.get("Answer"),
                "answer_type": data.get("AnswerType"),
                "definition": data.get("Definition"),
                "heading": data.get("Heading"),
                "image": data.get("Image"),
                "related_topics": [
                    {
                        "text": topic.get("Text"),
                        "url": topic.get("FirstURL"),
                    }
                    for topic in data.get("RelatedTopics", [])
                    if isinstance(topic, dict) and topic.get("Text")
                ][:10],
            }
            
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"query": query, "type": "instant"},
            )
        
        return result
    
    async def _fetch_html(self, query: str, num_results: int) -> FetchResult:
        """Fetch from HTML endpoint and parse results."""
        params = {
            "q": query,
        }
        
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AgenticCopilot/1.0)",
        }
        
        result = await self._make_request(
            self.HTML_URL,
            method="POST",
            headers=headers,
            params=params,
        )
        
        if result.success:
            results = self._parse_html(result.data, num_results)
            return FetchResult(
                success=len(results) > 0,
                source=self.source_name,
                data_type=self.data_type,
                data=[r.to_dict() for r in results],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"query": query, "type": "html", "results_count": len(results)},
            )
        
        return result
    
    def _parse_html(self, html: str, limit: int) -> List[SearchResult]:
        """Parse DuckDuckGo HTML results."""
        results = []
        
        # Simple regex parsing (in production, use BeautifulSoup)
        # Match result blocks
        result_pattern = r'<a rel="nofollow" class="result__a" href="([^"]+)"[^>]*>([^<]+)</a>'
        snippet_pattern = r'<a class="result__snippet"[^>]*>([^<]+)</a>'
        
        matches = re.findall(result_pattern, html)
        snippets = re.findall(snippet_pattern, html)
        
        for i, (url, title) in enumerate(matches[:limit]):
            snippet = snippets[i] if i < len(snippets) else ""
            
            # Decode URL
            if url.startswith("//duckduckgo.com/l/"):
                # Extract actual URL from redirect
                url_match = re.search(r'uddg=([^&]+)', url)
                if url_match:
                    url = urllib.parse.unquote(url_match.group(1))
            
            results.append(SearchResult(
                title=title.strip(),
                url=url,
                snippet=snippet.strip(),
                source=self.source_name,
                position=i + 1,
            ))
        
        return results
    
    async def search(self, query: str, num_results: int = 10) -> FetchResult:
        """Simple search interface."""
        return await self.fetch(query=query, num_results=num_results)
    
    async def instant_answer(self, query: str) -> FetchResult:
        """Get instant answer for a query."""
        return await self.fetch(query=query, use_instant=True)


class SerpAPIFetcher(DataFetcher):
    """
    Fetcher for SerpAPI (serpapi.com).
    
    Provides Google, Bing, YouTube, and other search results.
    
    Free tier: 100 searches/month
    """
    
    source_name = "serpapi"
    data_type = DataSource.SEARCH
    BASE_URL = "https://serpapi.com/search"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.1,
            cache_ttl=3600,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        query: str,
        engine: str = "google",
        num_results: int = 10,
        location: Optional[str] = None,
        **kwargs
    ) -> FetchResult:
        """
        Perform search via SerpAPI.
        
        Args:
            query: Search query
            engine: google, bing, youtube, etc.
            num_results: Number of results
            location: Location for localized results
        """
        params = {
            "api_key": self.api_key,
            "q": query,
            "engine": engine,
            "num": num_results,
        }
        
        if location:
            params["location"] = location
        
        result = await self._make_request(self.BASE_URL, params=params)
        
        if result.success:
            results = self._parse_results(result.data, engine)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[r.to_dict() for r in results],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "query": query,
                    "engine": engine,
                    "search_metadata": result.data.get("search_metadata"),
                }
            )
        
        return result
    
    def _parse_results(self, data: Dict, engine: str) -> List[SearchResult]:
        """Parse SerpAPI results."""
        results = []
        
        organic_results = data.get("organic_results", [])
        
        for i, item in enumerate(organic_results):
            date_published = None
            if item.get("date"):
                try:
                    date_published = datetime.strptime(item["date"], "%b %d, %Y")
                except:
                    pass
            
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("link", ""),
                snippet=item.get("snippet", ""),
                source=f"{self.source_name}:{engine}",
                position=item.get("position", i + 1),
                display_url=item.get("displayed_link"),
                date_published=date_published,
            ))
        
        return results
    
    async def google_search(self, query: str, num_results: int = 10) -> FetchResult:
        """Google search via SerpAPI."""
        return await self.fetch(query=query, engine="google", num_results=num_results)
    
    async def youtube_search(self, query: str, num_results: int = 10) -> FetchResult:
        """YouTube search via SerpAPI."""
        return await self.fetch(query=query, engine="youtube", num_results=num_results)


class SearchAggregator(DataAggregator):
    """Aggregates search results from multiple engines."""
    
    def __init__(
        self,
        google_api_key: Optional[str] = None,
        google_cse_id: Optional[str] = None,
        bing_api_key: Optional[str] = None,
        serpapi_key: Optional[str] = None,
    ):
        fetchers = []
        
        if google_api_key and google_cse_id:
            fetchers.append(GoogleSearchFetcher(
                api_key=google_api_key,
                search_engine_id=google_cse_id,
            ))
        
        if bing_api_key:
            fetchers.append(BingSearchFetcher(api_key=bing_api_key))
        
        if serpapi_key:
            fetchers.append(SerpAPIFetcher(api_key=serpapi_key))
        
        # DuckDuckGo always available
        fetchers.append(DuckDuckGoFetcher())
        
        super().__init__(fetchers)
    
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge and deduplicate search results."""
        all_results = []
        seen_urls = set()
        sources_used = []
        
        for result in results:
            if result.success and result.data:
                sources_used.append(result.source)
                
                items = result.data if isinstance(result.data, list) else []
                
                for item in items:
                    url = item.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        all_results.append(item)
        
        return FetchResult(
            success=len(all_results) > 0,
            source="search_aggregator",
            data_type=DataSource.SEARCH,
            data=all_results,
            metadata={
                "sources_used": sources_used,
                "total_results": len(all_results),
            }
        )
    
    async def search(self, query: str, num_results: int = 20) -> FetchResult:
        """Search across all configured engines."""
        tasks = []
        
        for fetcher in self.fetchers:
            if fetcher.is_configured():
                tasks.append(fetcher.search(query, num_results=num_results // len(self.fetchers) + 5))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        processed = [r for r in results if isinstance(r, FetchResult)]
        
        return self.merge_results(processed)
