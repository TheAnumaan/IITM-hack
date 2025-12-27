"""
News Data Fetchers

Production-ready fetchers for news from multiple sources:
- NewsAPI (newsapi.org) - Major news sources
- GNews API - Google News aggregator  
- RSS Feeds - Direct feed parsing
- Hacker News - Tech news from Y Combinator
"""

import asyncio
import aiohttp
import feedparser
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging

from .base import DataFetcher, FetchResult, DataSource, DataAggregator

logger = logging.getLogger(__name__)


@dataclass
class NewsArticle:
    """Standardized news article format."""
    title: str
    description: str
    content: str
    url: str
    source: str
    author: Optional[str]
    published_at: datetime
    image_url: Optional[str] = None
    category: Optional[str] = None
    sentiment: Optional[float] = None  # -1 to 1
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "content": self.content,
            "url": self.url,
            "source": self.source,
            "author": self.author,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "image_url": self.image_url,
            "category": self.category,
            "sentiment": self.sentiment,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text suitable for belief extraction."""
        return f"[{self.source}] {self.title}: {self.description or self.content[:500]}"


class NewsAPIFetcher(DataFetcher):
    """
    Fetcher for NewsAPI.org
    
    Features:
    - Top headlines by country/category
    - Everything search with date range
    - Source filtering
    
    Rate limit: 100 requests/day for free tier
    """
    
    source_name = "newsapi"
    data_type = DataSource.NEWS
    BASE_URL = "https://newsapi.org/v2"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.01,  # ~100/day = ~0.07/min
            cache_ttl=600,    # 10 minutes
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        query: Optional[str] = None,
        category: Optional[str] = None,
        country: str = "us",
        language: str = "en",
        page_size: int = 20,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        sources: Optional[List[str]] = None,
        **kwargs
    ) -> FetchResult:
        """
        Fetch news articles.
        
        Args:
            query: Search keywords
            category: business, entertainment, general, health, science, sports, technology
            country: 2-letter country code
            language: Language code
            page_size: Number of results (max 100)
            from_date: Start date for search
            to_date: End date for search
            sources: List of source IDs
        """
        headers = {"X-Api-Key": self.api_key}
        
        if query:
            # Use 'everything' endpoint for search
            url = f"{self.BASE_URL}/everything"
            params = {
                "q": query,
                "language": language,
                "pageSize": min(page_size, 100),
                "sortBy": "publishedAt",
            }
            
            if from_date:
                params["from"] = from_date.strftime("%Y-%m-%dT%H:%M:%S")
            if to_date:
                params["to"] = to_date.strftime("%Y-%m-%dT%H:%M:%S")
            if sources:
                params["sources"] = ",".join(sources)
        else:
            # Use 'top-headlines' endpoint
            url = f"{self.BASE_URL}/top-headlines"
            params = {
                "country": country,
                "pageSize": min(page_size, 100),
            }
            
            if category:
                params["category"] = category
            if sources:
                params["sources"] = ",".join(sources)
                del params["country"]  # Can't use both
        
        result = await self._make_request(url, headers=headers, params=params)
        
        if result.success:
            articles = self._parse_articles(result.data)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[a.to_dict() for a in articles],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "total_results": result.data.get("totalResults", 0),
                    "query": query,
                    "category": category,
                }
            )
        
        return result
    
    def _parse_articles(self, data: Dict) -> List[NewsArticle]:
        """Parse NewsAPI response into NewsArticle objects."""
        articles = []
        
        for item in data.get("articles", []):
            try:
                published = item.get("publishedAt")
                if published:
                    published = datetime.fromisoformat(published.replace("Z", "+00:00"))
                
                articles.append(NewsArticle(
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    content=item.get("content", ""),
                    url=item.get("url", ""),
                    source=item.get("source", {}).get("name", "Unknown"),
                    author=item.get("author"),
                    published_at=published,
                    image_url=item.get("urlToImage"),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse article: {e}")
        
        return articles


class GNewsFetcher(DataFetcher):
    """
    Fetcher for GNews API (gnews.io)
    
    Features:
    - Top headlines
    - Topic-based search
    - Full-text search
    
    Rate limit: 100 requests/day for free tier
    """
    
    source_name = "gnews"
    data_type = DataSource.NEWS
    BASE_URL = "https://gnews.io/api/v4"
    
    TOPICS = ["breaking-news", "world", "nation", "business", "technology", 
              "entertainment", "sports", "science", "health"]
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.01,
            cache_ttl=600,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        query: Optional[str] = None,
        topic: Optional[str] = None,
        country: str = "us",
        language: str = "en",
        max_results: int = 10,
        **kwargs
    ) -> FetchResult:
        """
        Fetch news from GNews.
        
        Args:
            query: Search query
            topic: One of: breaking-news, world, nation, business, technology,
                   entertainment, sports, science, health
            country: Country code
            language: Language code
            max_results: Max articles to return (max 100)
        """
        params = {
            "apikey": self.api_key,
            "lang": language,
            "country": country,
            "max": min(max_results, 100),
        }
        
        if query:
            url = f"{self.BASE_URL}/search"
            params["q"] = query
        elif topic and topic in self.TOPICS:
            url = f"{self.BASE_URL}/top-headlines"
            params["topic"] = topic
        else:
            url = f"{self.BASE_URL}/top-headlines"
        
        result = await self._make_request(url, params=params)
        
        if result.success:
            articles = self._parse_articles(result.data)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[a.to_dict() for a in articles],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "total_articles": result.data.get("totalArticles", 0),
                    "query": query,
                    "topic": topic,
                }
            )
        
        return result
    
    def _parse_articles(self, data: Dict) -> List[NewsArticle]:
        """Parse GNews response."""
        articles = []
        
        for item in data.get("articles", []):
            try:
                published = item.get("publishedAt")
                if published:
                    published = datetime.fromisoformat(published.replace("Z", "+00:00"))
                
                articles.append(NewsArticle(
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    content=item.get("content", ""),
                    url=item.get("url", ""),
                    source=item.get("source", {}).get("name", "Unknown"),
                    author=None,
                    published_at=published,
                    image_url=item.get("image"),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse GNews article: {e}")
        
        return articles


class RSSFeedFetcher(DataFetcher):
    """
    Fetcher for RSS/Atom feeds.
    
    No API key required. Supports any RSS 2.0 or Atom feed.
    Includes popular tech news feeds by default.
    """
    
    source_name = "rss"
    data_type = DataSource.NEWS
    
    # Popular RSS feeds
    DEFAULT_FEEDS = {
        "techcrunch": "https://techcrunch.com/feed/",
        "wired": "https://www.wired.com/feed/rss",
        "arstechnica": "https://feeds.arstechnica.com/arstechnica/index",
        "theverge": "https://www.theverge.com/rss/index.xml",
        "bbc": "http://feeds.bbci.co.uk/news/rss.xml",
        "reuters": "https://www.reutersagency.com/feed/",
        "hackernews": "https://hnrss.org/frontpage",
        "lobsters": "https://lobste.rs/rss",
        "reddit_tech": "https://www.reddit.com/r/technology/.rss",
    }
    
    def __init__(self, custom_feeds: Optional[Dict[str, str]] = None, **kwargs):
        super().__init__(
            rate_limit=2.0,  # RSS feeds are generally okay with higher rates
            cache_ttl=300,   # 5 minutes
            **kwargs
        )
        self.feeds = {**self.DEFAULT_FEEDS}
        if custom_feeds:
            self.feeds.update(custom_feeds)
    
    def is_configured(self) -> bool:
        return True  # No API key required
    
    async def fetch(
        self,
        feed_name: Optional[str] = None,
        feed_url: Optional[str] = None,
        max_items: int = 20,
        **kwargs
    ) -> FetchResult:
        """
        Fetch from RSS feed.
        
        Args:
            feed_name: Name of predefined feed
            feed_url: Custom feed URL
            max_items: Maximum items to return
        """
        if feed_url:
            url = feed_url
            source = "custom"
        elif feed_name and feed_name in self.feeds:
            url = self.feeds[feed_name]
            source = feed_name
        else:
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Unknown feed: {feed_name}. Available: {list(self.feeds.keys())}",
            )
        
        result = await self._make_request(url)
        
        if result.success:
            articles = self._parse_feed(result.data, source, max_items)
            return FetchResult(
                success=True,
                source=f"{self.source_name}:{source}",
                data_type=self.data_type,
                data=[a.to_dict() for a in articles],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "feed_name": source,
                    "feed_url": url,
                    "items_count": len(articles),
                }
            )
        
        return result
    
    def _parse_feed(self, content: str, source: str, max_items: int) -> List[NewsArticle]:
        """Parse RSS/Atom feed content."""
        articles = []
        
        try:
            feed = feedparser.parse(content)
            
            for entry in feed.entries[:max_items]:
                try:
                    # Parse published date
                    published = None
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        published = datetime(*entry.published_parsed[:6])
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        published = datetime(*entry.updated_parsed[:6])
                    
                    # Get content
                    content = ""
                    if hasattr(entry, 'content'):
                        content = entry.content[0].value if entry.content else ""
                    elif hasattr(entry, 'summary'):
                        content = entry.summary
                    
                    # Clean HTML
                    content = self._strip_html(content)
                    
                    articles.append(NewsArticle(
                        title=entry.get('title', ''),
                        description=self._strip_html(entry.get('summary', ''))[:500],
                        content=content,
                        url=entry.get('link', ''),
                        source=source,
                        author=entry.get('author'),
                        published_at=published,
                    ))
                except Exception as e:
                    logger.warning(f"Failed to parse RSS entry: {e}")
        
        except Exception as e:
            logger.error(f"Failed to parse RSS feed: {e}")
        
        return articles
    
    @staticmethod
    def _strip_html(text: str) -> str:
        """Remove HTML tags from text."""
        clean = re.compile('<.*?>')
        return re.sub(clean, '', text).strip()
    
    async def fetch_multiple(
        self,
        feed_names: Optional[List[str]] = None,
        max_items_per_feed: int = 10,
    ) -> FetchResult:
        """Fetch from multiple feeds in parallel."""
        feed_names = feed_names or list(self.feeds.keys())
        
        tasks = [
            self.fetch(feed_name=name, max_items=max_items_per_feed)
            for name in feed_names
            if name in self.feeds
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        all_articles = []
        errors = []
        
        for result in results:
            if isinstance(result, Exception):
                errors.append(str(result))
            elif result.success:
                all_articles.extend(result.data)
            else:
                errors.append(result.error)
        
        return FetchResult(
            success=len(all_articles) > 0,
            source=self.source_name,
            data_type=self.data_type,
            data=all_articles,
            metadata={
                "feeds_fetched": len(feed_names),
                "total_articles": len(all_articles),
                "errors": errors if errors else None,
            }
        )


class HackerNewsFetcher(DataFetcher):
    """
    Fetcher for Hacker News API.
    
    No API key required. Uses official Firebase API.
    """
    
    source_name = "hackernews"
    data_type = DataSource.NEWS
    BASE_URL = "https://hacker-news.firebaseio.com/v0"
    
    def __init__(self, **kwargs):
        super().__init__(
            rate_limit=5.0,  # HN API is generous
            cache_ttl=300,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return True
    
    async def fetch(
        self,
        story_type: str = "top",
        limit: int = 30,
        **kwargs
    ) -> FetchResult:
        """
        Fetch Hacker News stories.
        
        Args:
            story_type: top, new, best, ask, show, job
            limit: Number of stories to fetch
        """
        valid_types = ["top", "new", "best", "ask", "show", "job"]
        if story_type not in valid_types:
            story_type = "top"
        
        # Get story IDs
        ids_url = f"{self.BASE_URL}/{story_type}stories.json"
        ids_result = await self._make_request(ids_url)
        
        if not ids_result.success:
            return ids_result
        
        story_ids = ids_result.data[:limit]
        
        # Fetch story details in parallel
        stories = await self._fetch_stories(story_ids)
        
        return FetchResult(
            success=True,
            source=self.source_name,
            data_type=self.data_type,
            data=stories,
            cached=ids_result.cached,
            request_duration_ms=ids_result.request_duration_ms,
            metadata={
                "story_type": story_type,
                "stories_count": len(stories),
            }
        )
    
    async def _fetch_stories(self, story_ids: List[int]) -> List[Dict]:
        """Fetch multiple story details in parallel."""
        async def fetch_story(story_id: int) -> Optional[Dict]:
            url = f"{self.BASE_URL}/item/{story_id}.json"
            result = await self._make_request(url)
            if result.success and result.data:
                item = result.data
                return {
                    "id": item.get("id"),
                    "title": item.get("title", ""),
                    "url": item.get("url", f"https://news.ycombinator.com/item?id={story_id}"),
                    "score": item.get("score", 0),
                    "author": item.get("by"),
                    "comments_count": item.get("descendants", 0),
                    "created_at": datetime.fromtimestamp(item.get("time", 0)).isoformat(),
                    "type": item.get("type"),
                }
            return None
        
        tasks = [fetch_story(sid) for sid in story_ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        return [r for r in results if r and not isinstance(r, Exception)]
    
    async def fetch_story_with_comments(
        self,
        story_id: int,
        max_comments: int = 20,
    ) -> FetchResult:
        """Fetch a story with its top comments."""
        url = f"{self.BASE_URL}/item/{story_id}.json"
        result = await self._make_request(url)
        
        if not result.success:
            return result
        
        story = result.data
        comments = []
        
        if story.get("kids"):
            comment_ids = story["kids"][:max_comments]
            comments = await self._fetch_comments(comment_ids)
        
        return FetchResult(
            success=True,
            source=self.source_name,
            data_type=self.data_type,
            data={
                "story": {
                    "id": story.get("id"),
                    "title": story.get("title"),
                    "url": story.get("url"),
                    "text": story.get("text"),
                    "score": story.get("score"),
                    "author": story.get("by"),
                },
                "comments": comments,
            },
            metadata={"comments_count": len(comments)}
        )
    
    async def _fetch_comments(self, comment_ids: List[int]) -> List[Dict]:
        """Fetch comments."""
        async def fetch_comment(cid: int) -> Optional[Dict]:
            url = f"{self.BASE_URL}/item/{cid}.json"
            result = await self._make_request(url)
            if result.success and result.data and not result.data.get("deleted"):
                return {
                    "id": result.data.get("id"),
                    "text": result.data.get("text", ""),
                    "author": result.data.get("by"),
                    "created_at": datetime.fromtimestamp(
                        result.data.get("time", 0)
                    ).isoformat(),
                }
            return None
        
        tasks = [fetch_comment(cid) for cid in comment_ids]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        return [r for r in results if r and not isinstance(r, Exception)]


class NewsAggregator(DataAggregator):
    """
    Aggregates news from multiple sources.
    Deduplicates and ranks articles.
    """
    
    def __init__(
        self,
        newsapi_key: Optional[str] = None,
        gnews_key: Optional[str] = None,
        custom_rss_feeds: Optional[Dict[str, str]] = None,
    ):
        fetchers = []
        
        if newsapi_key:
            fetchers.append(NewsAPIFetcher(api_key=newsapi_key))
        
        if gnews_key:
            fetchers.append(GNewsFetcher(api_key=gnews_key))
        
        # Always include RSS and HN (no API key required)
        fetchers.append(RSSFeedFetcher(custom_feeds=custom_rss_feeds))
        fetchers.append(HackerNewsFetcher())
        
        super().__init__(fetchers)
    
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge and deduplicate articles from all sources."""
        all_articles = []
        seen_urls = set()
        sources_used = []
        
        for result in results:
            if result.success and result.data:
                sources_used.append(result.source)
                
                articles = result.data if isinstance(result.data, list) else [result.data]
                
                for article in articles:
                    url = article.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        all_articles.append(article)
        
        # Sort by recency
        all_articles.sort(
            key=lambda a: a.get("published_at") or a.get("created_at") or "",
            reverse=True
        )
        
        return FetchResult(
            success=len(all_articles) > 0,
            source="news_aggregator",
            data_type=DataSource.NEWS,
            data=all_articles,
            metadata={
                "sources_used": sources_used,
                "total_articles": len(all_articles),
                "deduplicated": len(seen_urls),
            }
        )
    
    async def search_news(
        self,
        query: str,
        max_results_per_source: int = 10,
    ) -> FetchResult:
        """Search for news across all sources."""
        tasks = []
        
        for fetcher in self.fetchers:
            if fetcher.is_configured():
                if isinstance(fetcher, (NewsAPIFetcher, GNewsFetcher)):
                    tasks.append(fetcher.fetch(query=query, page_size=max_results_per_source))
                elif isinstance(fetcher, HackerNewsFetcher):
                    # HN doesn't have search, fetch top stories
                    tasks.append(fetcher.fetch(limit=max_results_per_source))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        processed = [r for r in results if isinstance(r, FetchResult)]
        
        return self.merge_results(processed)
