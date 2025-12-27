"""
Live Data Fetchers Module

Production-ready data fetchers for real-time information:
- News from multiple sources
- Stock/Crypto market data
- Weather information
- Social media trends
- Web search results
- GitHub/Code repositories
"""

from .base import (
    DataFetcher,
    FetchResult,
    DataSource,
    RateLimiter,
    CacheManager,
)

from .news import (
    NewsAPIFetcher,
    GNewsFetcher,
    RSSFeedFetcher,
    HackerNewsFetcher,
    NewsAggregator,
)

from .financial import (
    AlphaVantageFetcher,
    FinnhubFetcher,
    CryptoFetcher,
    MarketDataAggregator,
)

from .weather import (
    OpenWeatherMapFetcher,
    WeatherAPIFetcher,
    WeatherAggregator,
)

from .social import (
    RedditFetcher,
    TwitterFetcher,
    SocialTrendsAggregator,
)

from .search import (
    GoogleSearchFetcher,
    BingSearchFetcher,
    DuckDuckGoFetcher,
    SearchAggregator,
)

from .github import (
    GitHubFetcher,
    GitHubTrendsFetcher,
)

__all__ = [
    # Base
    'DataFetcher',
    'FetchResult',
    'DataSource',
    'RateLimiter',
    'CacheManager',
    
    # News
    'NewsAPIFetcher',
    'GNewsFetcher',
    'RSSFeedFetcher',
    'HackerNewsFetcher',
    'NewsAggregator',
    
    # Financial
    'AlphaVantageFetcher',
    'FinnhubFetcher',
    'CryptoFetcher',
    'MarketDataAggregator',
    
    # Weather
    'OpenWeatherMapFetcher',
    'WeatherAPIFetcher',
    'WeatherAggregator',
    
    # Social
    'RedditFetcher',
    'TwitterFetcher',
    'SocialTrendsAggregator',
    
    # Search
    'GoogleSearchFetcher',
    'BingSearchFetcher',
    'DuckDuckGoFetcher',
    'SearchAggregator',
    
    # GitHub
    'GitHubFetcher',
    'GitHubTrendsFetcher',
]
