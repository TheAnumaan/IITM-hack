"""
Social Media Data Fetchers

Production-ready fetchers for social media trends:
- Reddit - Subreddit posts and comments
- Twitter/X - Tweets and trends (requires API key)
"""

import asyncio
import base64
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging

from .base import DataFetcher, FetchResult, DataSource, DataAggregator

logger = logging.getLogger(__name__)


@dataclass
class RedditPost:
    """Reddit post data."""
    id: str
    title: str
    selftext: str
    author: str
    subreddit: str
    score: int
    upvote_ratio: float
    num_comments: int
    url: str
    permalink: str
    created_utc: datetime
    is_self: bool
    link_flair_text: Optional[str]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "selftext": self.selftext[:1000] if self.selftext else "",
            "author": self.author,
            "subreddit": self.subreddit,
            "score": self.score,
            "upvote_ratio": self.upvote_ratio,
            "num_comments": self.num_comments,
            "url": self.url,
            "permalink": f"https://reddit.com{self.permalink}",
            "created_utc": self.created_utc.isoformat(),
            "is_self": self.is_self,
            "flair": self.link_flair_text,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        return f"[r/{self.subreddit}] {self.title} (Score: {self.score}, Comments: {self.num_comments})"


@dataclass
class Tweet:
    """Twitter/X post data."""
    id: str
    text: str
    author_id: str
    author_username: Optional[str]
    created_at: datetime
    retweet_count: int
    like_count: int
    reply_count: int
    quote_count: int
    language: Optional[str]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "created_at": self.created_at.isoformat(),
            "metrics": {
                "retweets": self.retweet_count,
                "likes": self.like_count,
                "replies": self.reply_count,
                "quotes": self.quote_count,
            },
            "language": self.language,
        }


class RedditFetcher(DataFetcher):
    """
    Fetcher for Reddit API.
    
    Can work with or without OAuth (public data).
    For OAuth, needs client_id and client_secret.
    
    Rate limits:
    - Without OAuth: 10 requests/minute
    - With OAuth: 60 requests/minute
    """
    
    source_name = "reddit"
    data_type = DataSource.SOCIAL
    BASE_URL = "https://www.reddit.com"
    OAUTH_URL = "https://oauth.reddit.com"
    
    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        user_agent: str = "AgenticCopilot/1.0",
        **kwargs
    ):
        # Lower rate limit without OAuth
        rate_limit = 1.0 if client_id else 0.15
        
        super().__init__(
            rate_limit=rate_limit,
            cache_ttl=300,
            **kwargs
        )
        
        self.client_id = client_id
        self.client_secret = client_secret
        self.user_agent = user_agent
        self._access_token = None
        self._token_expires = None
    
    def is_configured(self) -> bool:
        return True  # Works without OAuth too
    
    async def _get_access_token(self) -> Optional[str]:
        """Get OAuth access token."""
        if not self.client_id or not self.client_secret:
            return None
        
        # Check if token still valid
        if self._access_token and self._token_expires:
            if datetime.now() < self._token_expires:
                return self._access_token
        
        # Get new token
        import aiohttp
        
        auth = base64.b64encode(
            f"{self.client_id}:{self.client_secret}".encode()
        ).decode()
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://www.reddit.com/api/v1/access_token",
                headers={
                    "Authorization": f"Basic {auth}",
                    "User-Agent": self.user_agent,
                },
                data={
                    "grant_type": "client_credentials",
                }
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    self._access_token = data.get("access_token")
                    expires_in = data.get("expires_in", 3600)
                    from datetime import timedelta
                    self._token_expires = datetime.now() + timedelta(seconds=expires_in - 60)
                    return self._access_token
        
        return None
    
    async def fetch(
        self,
        subreddit: Optional[str] = None,
        endpoint: str = "hot",
        limit: int = 25,
        time_filter: str = "day",
        **kwargs
    ) -> FetchResult:
        """
        Fetch Reddit data.
        
        Args:
            subreddit: Subreddit name (without r/)
            endpoint: hot, new, top, rising, controversial, search
            limit: Number of posts (max 100)
            time_filter: For top/controversial: hour, day, week, month, year, all
        """
        headers = {"User-Agent": self.user_agent}
        
        # Try OAuth
        token = await self._get_access_token()
        if token:
            base_url = self.OAUTH_URL
            headers["Authorization"] = f"Bearer {token}"
        else:
            base_url = self.BASE_URL
        
        params = {
            "limit": min(limit, 100),
            "raw_json": 1,
        }
        
        if endpoint in ["top", "controversial"]:
            params["t"] = time_filter
        
        if subreddit:
            url = f"{base_url}/r/{subreddit}/{endpoint}.json"
        else:
            url = f"{base_url}/{endpoint}.json"
        
        if endpoint == "search":
            query = kwargs.get("query", "")
            params["q"] = query
            if subreddit:
                params["restrict_sr"] = "on"
            url = f"{base_url}/r/{subreddit}/search.json" if subreddit else f"{base_url}/search.json"
        
        result = await self._make_request(url, headers=headers, params=params)
        
        if result.success:
            posts = self._parse_posts(result.data)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=[p.to_dict() for p in posts],
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={
                    "subreddit": subreddit,
                    "endpoint": endpoint,
                    "count": len(posts),
                }
            )
        
        return result
    
    def _parse_posts(self, data: Dict) -> List[RedditPost]:
        """Parse Reddit API response."""
        posts = []
        
        listing = data.get("data", {}).get("children", [])
        
        for item in listing:
            if item.get("kind") != "t3":  # t3 = link/post
                continue
            
            post_data = item.get("data", {})
            
            try:
                posts.append(RedditPost(
                    id=post_data.get("id", ""),
                    title=post_data.get("title", ""),
                    selftext=post_data.get("selftext", ""),
                    author=post_data.get("author", "[deleted]"),
                    subreddit=post_data.get("subreddit", ""),
                    score=post_data.get("score", 0),
                    upvote_ratio=post_data.get("upvote_ratio", 0),
                    num_comments=post_data.get("num_comments", 0),
                    url=post_data.get("url", ""),
                    permalink=post_data.get("permalink", ""),
                    created_utc=datetime.fromtimestamp(post_data.get("created_utc", 0)),
                    is_self=post_data.get("is_self", False),
                    link_flair_text=post_data.get("link_flair_text"),
                ))
            except Exception as e:
                logger.warning(f"Failed to parse Reddit post: {e}")
        
        return posts
    
    async def get_subreddit_posts(
        self,
        subreddit: str,
        sort: str = "hot",
        limit: int = 25,
    ) -> FetchResult:
        """Get posts from a subreddit."""
        return await self.fetch(subreddit=subreddit, endpoint=sort, limit=limit)
    
    async def get_top_posts(
        self,
        subreddit: Optional[str] = None,
        time_filter: str = "day",
        limit: int = 25,
    ) -> FetchResult:
        """Get top posts."""
        return await self.fetch(
            subreddit=subreddit,
            endpoint="top",
            time_filter=time_filter,
            limit=limit,
        )
    
    async def search_posts(
        self,
        query: str,
        subreddit: Optional[str] = None,
        limit: int = 25,
    ) -> FetchResult:
        """Search Reddit posts."""
        return await self.fetch(
            subreddit=subreddit,
            endpoint="search",
            query=query,
            limit=limit,
        )
    
    async def get_trending_subreddits(self) -> FetchResult:
        """Get trending subreddits (from popular)."""
        return await self.fetch(subreddit=None, endpoint="hot", limit=50)


class TwitterFetcher(DataFetcher):
    """
    Fetcher for Twitter/X API v2.
    
    Requires Bearer Token from Twitter Developer Portal.
    
    Free tier: Very limited (1500 tweets/month read)
    Basic tier: 10000 tweets/month read
    """
    
    source_name = "twitter"
    data_type = DataSource.SOCIAL
    BASE_URL = "https://api.twitter.com/2"
    
    def __init__(self, bearer_token: str, **kwargs):
        super().__init__(
            api_key=bearer_token,
            rate_limit=0.033,  # ~2/minute to conserve quota
            cache_ttl=300,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        endpoint: str = "search",
        query: Optional[str] = None,
        max_results: int = 10,
        **kwargs
    ) -> FetchResult:
        """
        Fetch Twitter data.
        
        Args:
            endpoint: search, user_tweets, user_by_username
            query: Search query
            max_results: Results to return (10-100)
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
        }
        
        params = {
            "max_results": min(max_results, 100),
        }
        
        # Common tweet fields
        tweet_fields = "created_at,public_metrics,lang,author_id"
        
        if endpoint == "search":
            if not query:
                return FetchResult(
                    success=False,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=None,
                    error="Query required for search",
                )
            url = f"{self.BASE_URL}/tweets/search/recent"
            params["query"] = query
            params["tweet.fields"] = tweet_fields
        
        elif endpoint == "user_tweets":
            user_id = kwargs.get("user_id")
            if not user_id:
                return FetchResult(
                    success=False,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=None,
                    error="user_id required for user_tweets",
                )
            url = f"{self.BASE_URL}/users/{user_id}/tweets"
            params["tweet.fields"] = tweet_fields
        
        elif endpoint == "user_by_username":
            username = kwargs.get("username")
            if not username:
                return FetchResult(
                    success=False,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=None,
                    error="username required",
                )
            url = f"{self.BASE_URL}/users/by/username/{username}"
            params = {"user.fields": "description,public_metrics,created_at"}
        
        else:
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Invalid endpoint: {endpoint}",
            )
        
        result = await self._make_request(url, headers=headers, params=params)
        
        if result.success:
            parsed = self._parse_response(result.data, endpoint)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"endpoint": endpoint, "query": query},
            )
        
        return result
    
    def _parse_response(self, data: Dict, endpoint: str) -> Any:
        """Parse Twitter API response."""
        if endpoint in ["search", "user_tweets"]:
            tweets = []
            for tweet in data.get("data", []):
                metrics = tweet.get("public_metrics", {})
                
                created_at = tweet.get("created_at")
                if created_at:
                    created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                
                tweets.append(Tweet(
                    id=tweet.get("id", ""),
                    text=tweet.get("text", ""),
                    author_id=tweet.get("author_id", ""),
                    author_username=None,
                    created_at=created_at or datetime.now(),
                    retweet_count=metrics.get("retweet_count", 0),
                    like_count=metrics.get("like_count", 0),
                    reply_count=metrics.get("reply_count", 0),
                    quote_count=metrics.get("quote_count", 0),
                    language=tweet.get("lang"),
                ).to_dict())
            
            return tweets
        
        elif endpoint == "user_by_username":
            user = data.get("data", {})
            metrics = user.get("public_metrics", {})
            return {
                "id": user.get("id"),
                "username": user.get("username"),
                "name": user.get("name"),
                "description": user.get("description"),
                "followers_count": metrics.get("followers_count"),
                "following_count": metrics.get("following_count"),
                "tweet_count": metrics.get("tweet_count"),
                "created_at": user.get("created_at"),
            }
        
        return data
    
    async def search_tweets(self, query: str, max_results: int = 10) -> FetchResult:
        """Search for tweets."""
        return await self.fetch(endpoint="search", query=query, max_results=max_results)
    
    async def get_user_tweets(self, user_id: str, max_results: int = 10) -> FetchResult:
        """Get tweets from a user."""
        return await self.fetch(endpoint="user_tweets", user_id=user_id, max_results=max_results)
    
    async def get_user_by_username(self, username: str) -> FetchResult:
        """Get user info by username."""
        return await self.fetch(endpoint="user_by_username", username=username)


class SocialTrendsAggregator(DataAggregator):
    """Aggregates social media trends from multiple platforms."""
    
    def __init__(
        self,
        reddit_client_id: Optional[str] = None,
        reddit_client_secret: Optional[str] = None,
        twitter_bearer_token: Optional[str] = None,
    ):
        fetchers = []
        
        # Reddit works without OAuth
        fetchers.append(RedditFetcher(
            client_id=reddit_client_id,
            client_secret=reddit_client_secret,
        ))
        
        if twitter_bearer_token:
            fetchers.append(TwitterFetcher(bearer_token=twitter_bearer_token))
        
        super().__init__(fetchers)
    
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge social media data."""
        all_posts = []
        sources_used = []
        
        for result in results:
            if result.success and result.data:
                sources_used.append(result.source)
                if isinstance(result.data, list):
                    all_posts.extend(result.data)
        
        # Sort by engagement (score for Reddit, likes for Twitter)
        all_posts.sort(
            key=lambda p: p.get("score", 0) or p.get("metrics", {}).get("likes", 0),
            reverse=True
        )
        
        return FetchResult(
            success=len(all_posts) > 0,
            source="social_aggregator",
            data_type=DataSource.SOCIAL,
            data=all_posts,
            metadata={
                "sources_used": sources_used,
                "total_posts": len(all_posts),
            }
        )
    
    async def get_trending_topics(
        self,
        subreddits: List[str] = None,
        twitter_query: Optional[str] = None,
    ) -> FetchResult:
        """Get trending topics from all platforms."""
        tasks = []
        
        for fetcher in self.fetchers:
            if isinstance(fetcher, RedditFetcher):
                if subreddits:
                    for sub in subreddits[:3]:  # Limit to 3 subreddits
                        tasks.append(fetcher.get_top_posts(subreddit=sub, limit=10))
                else:
                    tasks.append(fetcher.get_trending_subreddits())
            
            elif isinstance(fetcher, TwitterFetcher) and twitter_query:
                tasks.append(fetcher.search_tweets(twitter_query))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        processed = [r for r in results if isinstance(r, FetchResult)]
        
        return self.merge_results(processed)
