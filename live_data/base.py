"""
Base Classes for Live Data Fetchers

Provides common functionality:
- Abstract base class for all fetchers
- Rate limiting with token bucket algorithm
- Response caching with TTL
- Error handling and retries
- Standardized result format
"""

import asyncio
import aiohttp
import hashlib
import json
import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
from functools import wraps
import threading
from collections import defaultdict

logger = logging.getLogger(__name__)


class DataSource(Enum):
    """Categories of data sources."""
    NEWS = "news"
    FINANCIAL = "financial"
    WEATHER = "weather"
    SOCIAL = "social"
    SEARCH = "search"
    CODE = "code"
    GOVERNMENT = "government"
    ACADEMIC = "academic"


@dataclass
class FetchResult:
    """Standardized result from any data fetcher."""
    success: bool
    source: str
    data_type: DataSource
    data: Any
    timestamp: datetime = field(default_factory=datetime.now)
    cached: bool = False
    cache_age_seconds: Optional[float] = None
    request_duration_ms: Optional[float] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "success": self.success,
            "source": self.source,
            "data_type": self.data_type.value,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "cached": self.cached,
            "cache_age_seconds": self.cache_age_seconds,
            "request_duration_ms": self.request_duration_ms,
            "error": self.error,
            "metadata": self.metadata,
        }
    
    def to_belief_content(self) -> str:
        """Convert to content suitable for belief extraction."""
        if not self.success:
            return ""
        
        if isinstance(self.data, str):
            return self.data
        elif isinstance(self.data, list):
            return "\n".join(str(item) for item in self.data)
        elif isinstance(self.data, dict):
            return json.dumps(self.data, indent=2)
        else:
            return str(self.data)


class RateLimiter:
    """
    Token bucket rate limiter for API requests.
    Thread-safe implementation.
    """
    
    def __init__(
        self,
        requests_per_second: float = 1.0,
        burst_size: int = 10,
    ):
        self.requests_per_second = requests_per_second
        self.burst_size = burst_size
        self.tokens = burst_size
        self.last_update = time.monotonic()
        self._lock = threading.Lock()
    
    def acquire(self, timeout: float = 30.0) -> bool:
        """
        Acquire a token for making a request.
        Blocks until a token is available or timeout.
        """
        deadline = time.monotonic() + timeout
        
        while True:
            with self._lock:
                now = time.monotonic()
                
                # Add tokens based on elapsed time
                elapsed = now - self.last_update
                self.tokens = min(
                    self.burst_size,
                    self.tokens + elapsed * self.requests_per_second
                )
                self.last_update = now
                
                if self.tokens >= 1:
                    self.tokens -= 1
                    return True
            
            # Check timeout
            if time.monotonic() >= deadline:
                return False
            
            # Wait a bit before retrying
            time.sleep(0.1)
    
    async def acquire_async(self, timeout: float = 30.0) -> bool:
        """Async version of acquire."""
        deadline = time.monotonic() + timeout
        
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self.last_update
                self.tokens = min(
                    self.burst_size,
                    self.tokens + elapsed * self.requests_per_second
                )
                self.last_update = now
                
                if self.tokens >= 1:
                    self.tokens -= 1
                    return True
            
            if time.monotonic() >= deadline:
                return False
            
            await asyncio.sleep(0.1)


class CacheManager:
    """
    In-memory cache with TTL support.
    Thread-safe implementation.
    """
    
    def __init__(self, default_ttl: int = 300):
        self.default_ttl = default_ttl
        self._cache: Dict[str, tuple] = {}  # key -> (value, expiry_time)
        self._lock = threading.Lock()
    
    def _make_key(self, *args, **kwargs) -> str:
        """Generate cache key from arguments."""
        key_data = json.dumps({"args": args, "kwargs": kwargs}, sort_keys=True)
        return hashlib.md5(key_data.encode()).hexdigest()
    
    def get(self, key: str) -> Optional[tuple]:
        """Get value from cache. Returns (value, age_seconds) or None."""
        with self._lock:
            if key in self._cache:
                value, expiry, created = self._cache[key]
                if time.time() < expiry:
                    age = time.time() - created
                    return (value, age)
                else:
                    del self._cache[key]
        return None
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Set value in cache with TTL."""
        ttl = ttl or self.default_ttl
        with self._lock:
            self._cache[key] = (value, time.time() + ttl, time.time())
    
    def delete(self, key: str) -> None:
        """Delete from cache."""
        with self._lock:
            self._cache.pop(key, None)
    
    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()
    
    def cleanup_expired(self) -> int:
        """Remove expired entries. Returns count of removed entries."""
        removed = 0
        now = time.time()
        
        with self._lock:
            expired_keys = [
                k for k, (_, expiry, _) in self._cache.items()
                if now >= expiry
            ]
            for key in expired_keys:
                del self._cache[key]
                removed += 1
        
        return removed


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exceptions: tuple = (Exception,),
):
    """Decorator for retry with exponential backoff."""
    def decorator(func: Callable):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            last_exception = None
            delay = base_delay
            
            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            f"Attempt {attempt + 1} failed: {e}. "
                            f"Retrying in {delay:.1f}s..."
                        )
                        await asyncio.sleep(delay)
                        delay = min(delay * 2, max_delay)
                    else:
                        logger.error(f"All {max_retries + 1} attempts failed")
            
            raise last_exception
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            last_exception = None
            delay = base_delay
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            f"Attempt {attempt + 1} failed: {e}. "
                            f"Retrying in {delay:.1f}s..."
                        )
                        time.sleep(delay)
                        delay = min(delay * 2, max_delay)
                    else:
                        logger.error(f"All {max_retries + 1} attempts failed")
            
            raise last_exception
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


class DataFetcher(ABC):
    """
    Abstract base class for all data fetchers.
    
    Provides:
    - Rate limiting
    - Response caching
    - Error handling
    - Metrics collection
    - Standardized result format
    """
    
    source_name: str = "base"
    data_type: DataSource = DataSource.NEWS
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        rate_limit: float = 1.0,
        cache_ttl: int = 300,
        timeout: int = 30,
        max_retries: int = 3,
    ):
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        
        self.rate_limiter = RateLimiter(
            requests_per_second=rate_limit,
            burst_size=int(rate_limit * 10),
        )
        self.cache = CacheManager(default_ttl=cache_ttl)
        
        # Metrics
        self._request_count = 0
        self._error_count = 0
        self._cache_hits = 0
        self._total_latency_ms = 0.0
    
    @abstractmethod
    async def fetch(self, **kwargs) -> FetchResult:
        """Fetch data from the source. Must be implemented by subclasses."""
        pass
    
    async def _make_request(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        use_cache: bool = True,
    ) -> FetchResult:
        """Make an HTTP request with rate limiting, caching, and error handling."""
        
        # Check cache first
        cache_key = self.cache._make_key(url, method, params, json_data)
        if use_cache:
            cached = self.cache.get(cache_key)
            if cached:
                value, age = cached
                self._cache_hits += 1
                return FetchResult(
                    success=True,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=value,
                    cached=True,
                    cache_age_seconds=age,
                )
        
        # Rate limiting
        if not await self.rate_limiter.acquire_async():
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error="Rate limit timeout",
            )
        
        # Make request
        start_time = time.monotonic()
        self._request_count += 1
        
        try:
            async with aiohttp.ClientSession() as session:
                request_kwargs = {
                    "url": url,
                    "headers": headers or {},
                    "params": params,
                    "timeout": aiohttp.ClientTimeout(total=self.timeout),
                }
                
                if json_data:
                    request_kwargs["json"] = json_data
                
                async with session.request(method, **request_kwargs) as response:
                    duration_ms = (time.monotonic() - start_time) * 1000
                    self._total_latency_ms += duration_ms
                    
                    if response.status >= 400:
                        self._error_count += 1
                        error_text = await response.text()
                        return FetchResult(
                            success=False,
                            source=self.source_name,
                            data_type=self.data_type,
                            data=None,
                            error=f"HTTP {response.status}: {error_text[:200]}",
                            request_duration_ms=duration_ms,
                        )
                    
                    # Parse response
                    content_type = response.headers.get("Content-Type", "")
                    if "application/json" in content_type:
                        data = await response.json()
                    else:
                        data = await response.text()
                    
                    # Cache successful response
                    if use_cache:
                        self.cache.set(cache_key, data)
                    
                    return FetchResult(
                        success=True,
                        source=self.source_name,
                        data_type=self.data_type,
                        data=data,
                        request_duration_ms=duration_ms,
                    )
        
        except asyncio.TimeoutError:
            self._error_count += 1
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error="Request timeout",
            )
        
        except aiohttp.ClientError as e:
            self._error_count += 1
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Client error: {str(e)}",
            )
        
        except Exception as e:
            self._error_count += 1
            logger.exception(f"Unexpected error in {self.source_name}")
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Unexpected error: {str(e)}",
            )
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get fetcher metrics."""
        return {
            "source": self.source_name,
            "request_count": self._request_count,
            "error_count": self._error_count,
            "cache_hits": self._cache_hits,
            "avg_latency_ms": (
                self._total_latency_ms / max(1, self._request_count)
            ),
            "error_rate": (
                self._error_count / max(1, self._request_count)
            ),
        }
    
    def is_configured(self) -> bool:
        """Check if fetcher is properly configured (has API key if required)."""
        return True  # Override in subclasses that require API keys


class DataAggregator(ABC):
    """
    Base class for aggregating data from multiple fetchers.
    Provides parallel fetching and result merging.
    """
    
    def __init__(self, fetchers: List[DataFetcher]):
        self.fetchers = fetchers
    
    async def fetch_all(self, **kwargs) -> List[FetchResult]:
        """Fetch from all sources in parallel."""
        tasks = [
            fetcher.fetch(**kwargs)
            for fetcher in self.fetchers
            if fetcher.is_configured()
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Convert exceptions to failed results
        processed = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed.append(FetchResult(
                    success=False,
                    source=self.fetchers[i].source_name,
                    data_type=self.fetchers[i].data_type,
                    data=None,
                    error=str(result),
                ))
            else:
                processed.append(result)
        
        return processed
    
    @abstractmethod
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge results from multiple sources. Must be implemented by subclasses."""
        pass
    
    async def fetch_merged(self, **kwargs) -> FetchResult:
        """Fetch from all sources and merge results."""
        results = await self.fetch_all(**kwargs)
        return self.merge_results(results)
    
    def get_all_metrics(self) -> Dict[str, Dict[str, Any]]:
        """Get metrics from all fetchers."""
        return {
            fetcher.source_name: fetcher.get_metrics()
            for fetcher in self.fetchers
        }
