"""
Redis Connector

Production-ready Redis connector with:
- Connection pooling
- Caching utilities
- Pub/Sub support
- Rate limiting helpers
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Callable, Union
import threading

logger = logging.getLogger(__name__)


@dataclass
class RedisResult:
    """Result of a Redis operation."""
    success: bool
    value: Any = None
    error: Optional[str] = None
    execution_time_ms: float = 0


class RedisConnector:
    """
    Redis connector with async support.
    
    Uses aioredis for async operations.
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        ssl: bool = False,
        max_connections: int = 100,
        decode_responses: bool = True,
    ):
        self.host = host
        self.port = port
        self.db = db
        self.password = password
        self.ssl = ssl
        self.max_connections = max_connections
        self.decode_responses = decode_responses
        
        self._redis = None
        self._connected = False
    
    async def connect(self) -> None:
        """Connect to Redis."""
        try:
            import redis.asyncio as aioredis
            
            self._redis = aioredis.Redis(
                host=self.host,
                port=self.port,
                db=self.db,
                password=self.password,
                ssl=self.ssl,
                max_connections=self.max_connections,
                decode_responses=self.decode_responses,
            )
            
            # Test connection
            await self._redis.ping()
            
            self._connected = True
            logger.info(f"Connected to Redis: {self.host}:{self.port}")
        
        except ImportError:
            logger.error("redis not installed. Install with: pip install redis")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    
    async def disconnect(self) -> None:
        """Disconnect from Redis."""
        if self._redis:
            await self._redis.close()
            self._connected = False
            logger.info("Disconnected from Redis")
    
    async def health_check(self) -> bool:
        """Check Redis connectivity."""
        try:
            await self._redis.ping()
            return True
        except:
            return False
    
    # Basic operations
    
    async def get(self, key: str) -> Optional[str]:
        """Get a value by key."""
        return await self._redis.get(key)
    
    async def set(
        self,
        key: str,
        value: str,
        ttl: Optional[int] = None,
    ) -> bool:
        """Set a value with optional TTL."""
        if ttl:
            return await self._redis.setex(key, ttl, value)
        return await self._redis.set(key, value)
    
    async def delete(self, *keys: str) -> int:
        """Delete one or more keys."""
        return await self._redis.delete(*keys)
    
    async def exists(self, *keys: str) -> int:
        """Check if keys exist."""
        return await self._redis.exists(*keys)
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set TTL on a key."""
        return await self._redis.expire(key, seconds)
    
    async def ttl(self, key: str) -> int:
        """Get TTL of a key."""
        return await self._redis.ttl(key)
    
    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        return await self._redis.keys(pattern)
    
    # Hash operations
    
    async def hget(self, name: str, key: str) -> Optional[str]:
        """Get a hash field."""
        return await self._redis.hget(name, key)
    
    async def hset(self, name: str, key: str, value: str) -> int:
        """Set a hash field."""
        return await self._redis.hset(name, key, value)
    
    async def hmset(self, name: str, mapping: Dict[str, str]) -> bool:
        """Set multiple hash fields."""
        return await self._redis.hmset(name, mapping)
    
    async def hgetall(self, name: str) -> Dict[str, str]:
        """Get all hash fields."""
        return await self._redis.hgetall(name)
    
    async def hdel(self, name: str, *keys: str) -> int:
        """Delete hash fields."""
        return await self._redis.hdel(name, *keys)
    
    # List operations
    
    async def lpush(self, name: str, *values: str) -> int:
        """Push to beginning of list."""
        return await self._redis.lpush(name, *values)
    
    async def rpush(self, name: str, *values: str) -> int:
        """Push to end of list."""
        return await self._redis.rpush(name, *values)
    
    async def lpop(self, name: str) -> Optional[str]:
        """Pop from beginning of list."""
        return await self._redis.lpop(name)
    
    async def rpop(self, name: str) -> Optional[str]:
        """Pop from end of list."""
        return await self._redis.rpop(name)
    
    async def lrange(self, name: str, start: int, end: int) -> List[str]:
        """Get range of list elements."""
        return await self._redis.lrange(name, start, end)
    
    async def llen(self, name: str) -> int:
        """Get list length."""
        return await self._redis.llen(name)
    
    # Set operations
    
    async def sadd(self, name: str, *values: str) -> int:
        """Add to set."""
        return await self._redis.sadd(name, *values)
    
    async def srem(self, name: str, *values: str) -> int:
        """Remove from set."""
        return await self._redis.srem(name, *values)
    
    async def smembers(self, name: str) -> set:
        """Get all set members."""
        return await self._redis.smembers(name)
    
    async def sismember(self, name: str, value: str) -> bool:
        """Check set membership."""
        return await self._redis.sismember(name, value)
    
    # Sorted set operations
    
    async def zadd(self, name: str, mapping: Dict[str, float]) -> int:
        """Add to sorted set."""
        return await self._redis.zadd(name, mapping)
    
    async def zrange(
        self,
        name: str,
        start: int,
        end: int,
        withscores: bool = False,
    ) -> List:
        """Get sorted set range."""
        return await self._redis.zrange(name, start, end, withscores=withscores)
    
    async def zrank(self, name: str, value: str) -> Optional[int]:
        """Get rank in sorted set."""
        return await self._redis.zrank(name, value)
    
    async def zscore(self, name: str, value: str) -> Optional[float]:
        """Get score in sorted set."""
        return await self._redis.zscore(name, value)
    
    # JSON operations (requires RedisJSON module)
    
    async def json_set(self, key: str, path: str, value: Any) -> bool:
        """Set JSON value."""
        try:
            return await self._redis.execute_command(
                "JSON.SET", key, path, json.dumps(value)
            )
        except Exception as e:
            logger.error(f"JSON.SET failed: {e}")
            return False
    
    async def json_get(self, key: str, path: str = ".") -> Any:
        """Get JSON value."""
        try:
            result = await self._redis.execute_command("JSON.GET", key, path)
            return json.loads(result) if result else None
        except Exception as e:
            logger.error(f"JSON.GET failed: {e}")
            return None


class RedisCache:
    """
    High-level caching utilities using Redis.
    """
    
    def __init__(self, connector: RedisConnector, prefix: str = "cache"):
        self.connector = connector
        self.prefix = prefix
    
    def _make_key(self, key: str) -> str:
        """Generate prefixed cache key."""
        return f"{self.prefix}:{key}"
    
    async def get(self, key: str) -> Optional[Any]:
        """Get cached value (auto-deserializes JSON)."""
        value = await self.connector.get(self._make_key(key))
        if value:
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: int = 3600,
    ) -> bool:
        """Set cached value (auto-serializes to JSON)."""
        if isinstance(value, (dict, list)):
            value = json.dumps(value)
        return await self.connector.set(self._make_key(key), value, ttl)
    
    async def delete(self, key: str) -> bool:
        """Delete cached value."""
        return await self.connector.delete(self._make_key(key)) > 0
    
    async def get_or_set(
        self,
        key: str,
        factory: Callable,
        ttl: int = 3600,
    ) -> Any:
        """Get cached value or compute and cache it."""
        value = await self.get(key)
        if value is not None:
            return value
        
        # Compute value
        if asyncio.iscoroutinefunction(factory):
            value = await factory()
        else:
            value = factory()
        
        # Cache it
        await self.set(key, value, ttl)
        
        return value
    
    async def invalidate_pattern(self, pattern: str) -> int:
        """Invalidate all keys matching pattern."""
        keys = await self.connector.keys(f"{self.prefix}:{pattern}")
        if keys:
            return await self.connector.delete(*keys)
        return 0
    
    async def get_many(self, keys: List[str]) -> Dict[str, Any]:
        """Get multiple cached values."""
        result = {}
        for key in keys:
            value = await self.get(key)
            if value is not None:
                result[key] = value
        return result
    
    async def set_many(
        self,
        items: Dict[str, Any],
        ttl: int = 3600,
    ) -> None:
        """Set multiple cached values."""
        for key, value in items.items():
            await self.set(key, value, ttl)


class RedisPubSub:
    """
    Redis Pub/Sub for real-time messaging.
    """
    
    def __init__(self, connector: RedisConnector, prefix: str = "pubsub"):
        self.connector = connector
        self.prefix = prefix
        self._pubsub = None
        self._handlers: Dict[str, List[Callable]] = {}
        self._running = False
    
    def _make_channel(self, channel: str) -> str:
        """Generate prefixed channel name."""
        return f"{self.prefix}:{channel}"
    
    async def publish(self, channel: str, message: Any) -> int:
        """Publish message to channel."""
        if isinstance(message, (dict, list)):
            message = json.dumps(message)
        return await self.connector._redis.publish(
            self._make_channel(channel), message
        )
    
    async def subscribe(
        self,
        channel: str,
        handler: Callable[[str, Any], None],
    ) -> None:
        """Subscribe to a channel with a handler."""
        if not self._pubsub:
            self._pubsub = self.connector._redis.pubsub()
        
        full_channel = self._make_channel(channel)
        
        if full_channel not in self._handlers:
            self._handlers[full_channel] = []
            await self._pubsub.subscribe(full_channel)
        
        self._handlers[full_channel].append(handler)
    
    async def unsubscribe(self, channel: str) -> None:
        """Unsubscribe from a channel."""
        if self._pubsub:
            full_channel = self._make_channel(channel)
            await self._pubsub.unsubscribe(full_channel)
            self._handlers.pop(full_channel, None)
    
    async def start_listening(self) -> None:
        """Start listening for messages."""
        if not self._pubsub:
            return
        
        self._running = True
        
        while self._running:
            try:
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0,
                )
                
                if message:
                    channel = message["channel"]
                    data = message["data"]
                    
                    # Try to parse JSON
                    try:
                        data = json.loads(data)
                    except:
                        pass
                    
                    # Call handlers
                    for handler in self._handlers.get(channel, []):
                        try:
                            if asyncio.iscoroutinefunction(handler):
                                await handler(channel, data)
                            else:
                                handler(channel, data)
                        except Exception as e:
                            logger.error(f"Handler error: {e}")
            
            except Exception as e:
                logger.error(f"PubSub error: {e}")
                await asyncio.sleep(1)
    
    async def stop_listening(self) -> None:
        """Stop listening for messages."""
        self._running = False
        if self._pubsub:
            await self._pubsub.close()


class RedisRateLimiter:
    """
    Rate limiter using Redis.
    Implements sliding window algorithm.
    """
    
    def __init__(
        self,
        connector: RedisConnector,
        prefix: str = "ratelimit",
    ):
        self.connector = connector
        self.prefix = prefix
    
    def _make_key(self, identifier: str, window: str) -> str:
        """Generate rate limit key."""
        return f"{self.prefix}:{identifier}:{window}"
    
    async def is_allowed(
        self,
        identifier: str,
        limit: int,
        window_seconds: int = 60,
    ) -> tuple:
        """
        Check if request is allowed under rate limit.
        
        Returns:
            (allowed: bool, remaining: int, reset_time: float)
        """
        now = time.time()
        window_start = int(now / window_seconds) * window_seconds
        key = self._make_key(identifier, str(window_start))
        
        # Get current count
        current = await self.connector.get(key)
        current = int(current) if current else 0
        
        if current >= limit:
            reset_time = window_start + window_seconds
            return (False, 0, reset_time)
        
        # Increment counter
        await self.connector._redis.incr(key)
        await self.connector.expire(key, window_seconds)
        
        remaining = limit - current - 1
        reset_time = window_start + window_seconds
        
        return (True, remaining, reset_time)
    
    async def get_usage(
        self,
        identifier: str,
        window_seconds: int = 60,
    ) -> int:
        """Get current usage count."""
        now = time.time()
        window_start = int(now / window_seconds) * window_seconds
        key = self._make_key(identifier, str(window_start))
        
        current = await self.connector.get(key)
        return int(current) if current else 0


class RedisSessionStore:
    """
    Session storage using Redis.
    """
    
    def __init__(
        self,
        connector: RedisConnector,
        prefix: str = "session",
        ttl: int = 86400,  # 24 hours
    ):
        self.connector = connector
        self.prefix = prefix
        self.default_ttl = ttl
    
    def _make_key(self, session_id: str) -> str:
        """Generate session key."""
        return f"{self.prefix}:{session_id}"
    
    async def create(
        self,
        session_id: str,
        data: Dict[str, Any],
        ttl: Optional[int] = None,
    ) -> bool:
        """Create a new session."""
        key = self._make_key(session_id)
        data["created_at"] = datetime.now().isoformat()
        return await self.connector.set(key, json.dumps(data), ttl or self.default_ttl)
    
    async def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session data."""
        key = self._make_key(session_id)
        data = await self.connector.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def update(
        self,
        session_id: str,
        data: Dict[str, Any],
        extend_ttl: bool = True,
    ) -> bool:
        """Update session data."""
        key = self._make_key(session_id)
        existing = await self.get(session_id)
        
        if not existing:
            return False
        
        existing.update(data)
        existing["updated_at"] = datetime.now().isoformat()
        
        result = await self.connector.set(key, json.dumps(existing))
        
        if extend_ttl:
            await self.connector.expire(key, self.default_ttl)
        
        return result
    
    async def delete(self, session_id: str) -> bool:
        """Delete a session."""
        key = self._make_key(session_id)
        return await self.connector.delete(key) > 0
    
    async def exists(self, session_id: str) -> bool:
        """Check if session exists."""
        key = self._make_key(session_id)
        return await self.connector.exists(key) > 0
    
    async def touch(self, session_id: str) -> bool:
        """Extend session TTL."""
        key = self._make_key(session_id)
        return await self.connector.expire(key, self.default_ttl)
