"""
LLM Manager

Unified interface for managing multiple LLM providers.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Type

from .providers import (
    LLMProvider,
    OpenAIProvider,
    AnthropicProvider,
    GoogleProvider,
    OllamaProvider,
    Message,
    LLMResponse,
)

logger = logging.getLogger(__name__)


@dataclass
class ProviderConfig:
    """Configuration for an LLM provider."""
    name: str
    provider_class: Type[LLMProvider]
    api_key: Optional[str] = None
    model: Optional[str] = None
    priority: int = 0
    enabled: bool = True
    rate_limit: int = 100  # requests per minute
    extra_config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class UsageStats:
    """Usage statistics for a provider."""
    requests: int = 0
    tokens: int = 0
    errors: int = 0
    total_latency_ms: float = 0
    last_used: Optional[datetime] = None
    
    @property
    def avg_latency_ms(self) -> float:
        return self.total_latency_ms / self.requests if self.requests > 0 else 0


class LLMManager:
    """
    Unified manager for multiple LLM providers.
    
    Features:
    - Multiple provider support
    - Automatic fallback
    - Load balancing
    - Usage tracking
    - Rate limiting
    """
    
    PROVIDER_CLASSES = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "google": GoogleProvider,
        "ollama": OllamaProvider,
    }
    
    def __init__(
        self,
        default_provider: str = "openai",
        enable_fallback: bool = True,
        max_retries: int = 3,
    ):
        self.default_provider = default_provider
        self.enable_fallback = enable_fallback
        self.max_retries = max_retries
        
        self._providers: Dict[str, LLMProvider] = {}
        self._configs: Dict[str, ProviderConfig] = {}
        self._stats: Dict[str, UsageStats] = {}
        self._rate_limits: Dict[str, List[datetime]] = {}
    
    def register_provider(
        self,
        name: str,
        provider: Optional[LLMProvider] = None,
        config: Optional[ProviderConfig] = None,
    ) -> None:
        """Register an LLM provider."""
        if provider:
            self._providers[name] = provider
        elif config:
            self._configs[name] = config
            self._providers[name] = self._create_provider(config)
        
        self._stats[name] = UsageStats()
        self._rate_limits[name] = []
        
        logger.info(f"Registered LLM provider: {name}")
    
    def _create_provider(self, config: ProviderConfig) -> LLMProvider:
        """Create a provider from config."""
        kwargs = {"api_key": config.api_key}
        if config.model:
            kwargs["model"] = config.model
        kwargs.update(config.extra_config)
        
        return config.provider_class(**kwargs)
    
    def get_provider(self, name: Optional[str] = None) -> LLMProvider:
        """Get a provider by name."""
        name = name or self.default_provider
        
        if name not in self._providers:
            raise ValueError(f"Provider not registered: {name}")
        
        return self._providers[name]
    
    def _check_rate_limit(self, provider_name: str) -> bool:
        """Check if provider is within rate limits."""
        config = self._configs.get(provider_name)
        if not config:
            return True
        
        now = datetime.now()
        minute_ago = datetime.now().replace(second=0, microsecond=0)
        
        # Clean old entries
        self._rate_limits[provider_name] = [
            t for t in self._rate_limits[provider_name]
            if t >= minute_ago
        ]
        
        return len(self._rate_limits[provider_name]) < config.rate_limit
    
    def _record_request(self, provider_name: str) -> None:
        """Record a request for rate limiting."""
        self._rate_limits[provider_name].append(datetime.now())
    
    async def complete(
        self,
        messages: List[Message],
        provider: Optional[str] = None,
        **kwargs,
    ) -> LLMResponse:
        """Generate a completion with automatic fallback."""
        provider_name = provider or self.default_provider
        providers_to_try = [provider_name]
        
        if self.enable_fallback:
            # Add fallback providers
            for name in self._providers:
                if name != provider_name and name not in providers_to_try:
                    providers_to_try.append(name)
        
        last_error = None
        
        for name in providers_to_try:
            if not self._check_rate_limit(name):
                logger.warning(f"Rate limit exceeded for {name}")
                continue
            
            for attempt in range(self.max_retries):
                try:
                    self._record_request(name)
                    
                    provider_instance = self._providers[name]
                    response = await provider_instance.complete(messages, **kwargs)
                    
                    # Update stats
                    stats = self._stats[name]
                    stats.requests += 1
                    stats.tokens += response.usage.get("total_tokens", 0)
                    stats.total_latency_ms += response.latency_ms
                    stats.last_used = datetime.now()
                    
                    return response
                    
                except Exception as e:
                    last_error = e
                    self._stats[name].errors += 1
                    logger.warning(f"Provider {name} failed (attempt {attempt + 1}): {e}")
                    
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(2 ** attempt)  # Exponential backoff
        
        raise last_error or RuntimeError("All providers failed")
    
    async def stream(
        self,
        messages: List[Message],
        provider: Optional[str] = None,
        **kwargs,
    ):
        """Stream a completion."""
        provider_name = provider or self.default_provider
        provider_instance = self._providers[provider_name]
        
        self._record_request(provider_name)
        
        async for chunk in provider_instance.stream(messages, **kwargs):
            yield chunk
        
        self._stats[provider_name].requests += 1
        self._stats[provider_name].last_used = datetime.now()
    
    async def embed(
        self,
        texts: List[str],
        provider: Optional[str] = None,
    ) -> List[List[float]]:
        """Generate embeddings."""
        provider_name = provider or self.default_provider
        provider_instance = self._providers[provider_name]
        
        self._record_request(provider_name)
        embeddings = await provider_instance.embed(texts)
        
        self._stats[provider_name].requests += 1
        self._stats[provider_name].last_used = datetime.now()
        
        return embeddings
    
    def get_stats(self, provider: Optional[str] = None) -> Dict[str, Any]:
        """Get usage statistics."""
        if provider:
            stats = self._stats.get(provider)
            if not stats:
                return {}
            return {
                "requests": stats.requests,
                "tokens": stats.tokens,
                "errors": stats.errors,
                "avg_latency_ms": stats.avg_latency_ms,
                "last_used": stats.last_used.isoformat() if stats.last_used else None,
            }
        
        return {
            name: {
                "requests": stats.requests,
                "tokens": stats.tokens,
                "errors": stats.errors,
                "avg_latency_ms": stats.avg_latency_ms,
                "last_used": stats.last_used.isoformat() if stats.last_used else None,
            }
            for name, stats in self._stats.items()
        }
    
    def reset_stats(self, provider: Optional[str] = None) -> None:
        """Reset usage statistics."""
        if provider:
            self._stats[provider] = UsageStats()
        else:
            for name in self._stats:
                self._stats[name] = UsageStats()
    
    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> "LLMManager":
        """Create manager from configuration dict."""
        manager = cls(
            default_provider=config.get("default_provider", "openai"),
            enable_fallback=config.get("enable_fallback", True),
            max_retries=config.get("max_retries", 3),
        )
        
        for name, provider_config in config.get("providers", {}).items():
            provider_type = provider_config.get("type", name)
            
            if provider_type not in cls.PROVIDER_CLASSES:
                logger.warning(f"Unknown provider type: {provider_type}")
                continue
            
            pc = ProviderConfig(
                name=name,
                provider_class=cls.PROVIDER_CLASSES[provider_type],
                api_key=provider_config.get("api_key"),
                model=provider_config.get("model"),
                priority=provider_config.get("priority", 0),
                enabled=provider_config.get("enabled", True),
                rate_limit=provider_config.get("rate_limit", 100),
                extra_config=provider_config.get("extra", {}),
            )
            
            if pc.enabled:
                manager.register_provider(name, config=pc)
        
        return manager


# Convenience function

def create_llm_manager(
    openai_api_key: Optional[str] = None,
    anthropic_api_key: Optional[str] = None,
    google_api_key: Optional[str] = None,
    ollama_host: Optional[str] = None,
    default_provider: str = "openai",
) -> LLMManager:
    """Create an LLM manager with common providers."""
    manager = LLMManager(default_provider=default_provider)
    
    if openai_api_key:
        manager.register_provider(
            "openai",
            OpenAIProvider(api_key=openai_api_key),
        )
    
    if anthropic_api_key:
        manager.register_provider(
            "anthropic",
            AnthropicProvider(api_key=anthropic_api_key),
        )
    
    if google_api_key:
        manager.register_provider(
            "google",
            GoogleProvider(api_key=google_api_key),
        )
    
    if ollama_host:
        manager.register_provider(
            "ollama",
            OllamaProvider(host=ollama_host),
        )
    
    return manager
