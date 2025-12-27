"""
Production Configuration Management

Centralized configuration with environment variables, validation, and secrets management.
Supports multiple environments: development, staging, production.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from enum import Enum
from pathlib import Path
import json
import logging


class Environment(Enum):
    """Deployment environments."""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


@dataclass
class DatabaseConfig:
    """Database configuration."""
    host: str = "localhost"
    port: int = 5432
    database: str = "copilot_db"
    username: str = "copilot"
    password: str = ""
    pool_size: int = 10
    max_overflow: int = 20
    ssl_mode: str = "prefer"
    
    @property
    def connection_url(self) -> str:
        """Get SQLAlchemy connection URL."""
        return f"postgresql://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"


@dataclass
class RedisConfig:
    """Redis cache configuration."""
    host: str = "localhost"
    port: int = 6379
    password: str = ""
    db: int = 0
    max_connections: int = 50
    socket_timeout: int = 5
    
    @property
    def connection_url(self) -> str:
        """Get Redis connection URL."""
        auth = f":{self.password}@" if self.password else ""
        return f"redis://{auth}{self.host}:{self.port}/{self.db}"


@dataclass
class APIKeysConfig:
    """External API keys configuration."""
    # News APIs
    newsapi_key: str = ""
    gnews_key: str = ""
    
    # Financial Data
    alpha_vantage_key: str = ""
    finnhub_key: str = ""
    polygon_key: str = ""
    
    # Weather
    openweathermap_key: str = ""
    weatherapi_key: str = ""
    
    # Social Media
    twitter_bearer_token: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    
    # AI/LLM
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    cohere_api_key: str = ""
    
    # Search Engines
    google_api_key: str = ""
    google_cse_id: str = ""
    bing_api_key: str = ""
    serpapi_key: str = ""
    
    # GitHub
    github_token: str = ""


@dataclass
class ScraperConfig:
    """Web scraper configuration."""
    user_agent: str = "AgenticCopilot/1.0 (Production Research Bot)"
    request_timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    rate_limit_requests_per_second: float = 2.0
    max_concurrent_requests: int = 10
    respect_robots_txt: bool = True
    cache_responses: bool = True
    cache_ttl_seconds: int = 3600


@dataclass
class MonitoringConfig:
    """Monitoring and observability configuration."""
    enable_metrics: bool = True
    metrics_port: int = 9090
    enable_tracing: bool = True
    jaeger_host: str = "localhost"
    jaeger_port: int = 6831
    log_level: str = "INFO"
    log_format: str = "json"
    enable_health_checks: bool = True
    health_check_interval: int = 30


@dataclass
class PathwayConfig:
    """Pathway streaming configuration."""
    data_directory: str = "/tmp/copilot_data"
    monitor_interval: int = 5
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    vector_index_type: str = "usearch"
    enable_persistence: bool = True
    persistence_path: str = "/tmp/copilot_state"


@dataclass
class AgentConfig:
    """Agent configuration."""
    max_reasoning_steps: int = 10
    confidence_threshold: float = 0.7
    enable_multi_hop_reasoning: bool = True
    max_beliefs_per_query: int = 50
    contradiction_detection_enabled: bool = True
    llm_model: str = "gpt-4-turbo-preview"
    llm_temperature: float = 0.7
    llm_max_tokens: int = 4096


@dataclass
class AppConfig:
    """Main application configuration."""
    # Environment
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = False
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8888
    workers: int = 4
    
    # Security
    secret_key: str = ""
    cors_origins: List[str] = field(default_factory=lambda: ["*"])
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 100
    
    # Components
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    redis: RedisConfig = field(default_factory=RedisConfig)
    api_keys: APIKeysConfig = field(default_factory=APIKeysConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    pathway: PathwayConfig = field(default_factory=PathwayConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)


class ConfigurationManager:
    """
    Centralized configuration manager.
    Loads from environment variables and config files.
    """
    
    _instance: Optional['ConfigurationManager'] = None
    _config: Optional[AppConfig] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @classmethod
    def get_config(cls) -> AppConfig:
        """Get the current configuration."""
        if cls._config is None:
            cls._config = cls._load_config()
        return cls._config
    
    @classmethod
    def reload_config(cls) -> AppConfig:
        """Reload configuration from environment."""
        cls._config = cls._load_config()
        return cls._config
    
    @classmethod
    def _load_config(cls) -> AppConfig:
        """Load configuration from environment variables and files."""
        # Load .env file if exists
        env_file = Path(".env")
        if env_file.exists():
            cls._load_env_file(env_file)
        
        # Determine environment
        env_name = os.getenv("APP_ENV", "development").lower()
        environment = Environment(env_name) if env_name in [e.value for e in Environment] else Environment.DEVELOPMENT
        
        config = AppConfig(
            environment=environment,
            debug=os.getenv("DEBUG", "false").lower() == "true",
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8888")),
            workers=int(os.getenv("WORKERS", "4")),
            secret_key=os.getenv("SECRET_KEY", "change-me-in-production"),
            cors_origins=os.getenv("CORS_ORIGINS", "*").split(","),
            rate_limit_enabled=os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true",
            rate_limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MINUTE", "100")),
            
            database=DatabaseConfig(
                host=os.getenv("DB_HOST", "localhost"),
                port=int(os.getenv("DB_PORT", "5432")),
                database=os.getenv("DB_NAME", "copilot_db"),
                username=os.getenv("DB_USER", "copilot"),
                password=os.getenv("DB_PASSWORD", ""),
                pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
            ),
            
            redis=RedisConfig(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", "6379")),
                password=os.getenv("REDIS_PASSWORD", ""),
                db=int(os.getenv("REDIS_DB", "0")),
            ),
            
            api_keys=APIKeysConfig(
                # News
                newsapi_key=os.getenv("NEWSAPI_KEY", ""),
                gnews_key=os.getenv("GNEWS_KEY", ""),
                
                # Financial
                alpha_vantage_key=os.getenv("ALPHA_VANTAGE_KEY", ""),
                finnhub_key=os.getenv("FINNHUB_KEY", ""),
                polygon_key=os.getenv("POLYGON_KEY", ""),
                
                # Weather
                openweathermap_key=os.getenv("OPENWEATHERMAP_KEY", ""),
                weatherapi_key=os.getenv("WEATHERAPI_KEY", ""),
                
                # Social
                twitter_bearer_token=os.getenv("TWITTER_BEARER_TOKEN", ""),
                reddit_client_id=os.getenv("REDDIT_CLIENT_ID", ""),
                reddit_client_secret=os.getenv("REDDIT_CLIENT_SECRET", ""),
                
                # AI
                openai_api_key=os.getenv("OPENAI_API_KEY", ""),
                anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
                cohere_api_key=os.getenv("COHERE_API_KEY", ""),
                
                # Search
                google_api_key=os.getenv("GOOGLE_API_KEY", ""),
                google_cse_id=os.getenv("GOOGLE_CSE_ID", ""),
                bing_api_key=os.getenv("BING_API_KEY", ""),
                serpapi_key=os.getenv("SERPAPI_KEY", ""),
                
                # GitHub
                github_token=os.getenv("GITHUB_TOKEN", ""),
            ),
            
            scraper=ScraperConfig(
                user_agent=os.getenv("SCRAPER_USER_AGENT", "AgenticCopilot/1.0"),
                request_timeout=int(os.getenv("SCRAPER_TIMEOUT", "30")),
                max_retries=int(os.getenv("SCRAPER_MAX_RETRIES", "3")),
                rate_limit_requests_per_second=float(os.getenv("SCRAPER_RATE_LIMIT", "2.0")),
            ),
            
            monitoring=MonitoringConfig(
                enable_metrics=os.getenv("ENABLE_METRICS", "true").lower() == "true",
                metrics_port=int(os.getenv("METRICS_PORT", "9090")),
                log_level=os.getenv("LOG_LEVEL", "INFO"),
                log_format=os.getenv("LOG_FORMAT", "json"),
            ),
            
            pathway=PathwayConfig(
                data_directory=os.getenv("DATA_DIRECTORY", "/tmp/copilot_data"),
                monitor_interval=int(os.getenv("MONITOR_INTERVAL", "5")),
                embedding_model=os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            ),
            
            agent=AgentConfig(
                max_reasoning_steps=int(os.getenv("MAX_REASONING_STEPS", "10")),
                confidence_threshold=float(os.getenv("CONFIDENCE_THRESHOLD", "0.7")),
                llm_model=os.getenv("LLM_MODEL", "gpt-4-turbo-preview"),
                llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.7")),
            ),
        )
        
        return config
    
    @staticmethod
    def _load_env_file(path: Path) -> None:
        """Load environment variables from a file."""
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"\''))
    
    @classmethod
    def validate_config(cls) -> List[str]:
        """Validate configuration and return list of issues."""
        config = cls.get_config()
        issues = []
        
        # Check required API keys based on environment
        if config.environment == Environment.PRODUCTION:
            if not config.secret_key or config.secret_key == "change-me-in-production":
                issues.append("SECRET_KEY must be set in production")
            
            if not config.api_keys.openai_api_key:
                issues.append("OPENAI_API_KEY is required for LLM functionality")
        
        # Check database configuration
        if config.environment in [Environment.STAGING, Environment.PRODUCTION]:
            if not config.database.password:
                issues.append("Database password should be set for non-development environments")
        
        return issues


# Convenience function
def get_config() -> AppConfig:
    """Get the current application configuration."""
    return ConfigurationManager.get_config()


# Export commonly used configs
__all__ = [
    'Environment',
    'DatabaseConfig',
    'RedisConfig',
    'APIKeysConfig',
    'ScraperConfig',
    'MonitoringConfig',
    'PathwayConfig',
    'AgentConfig',
    'AppConfig',
    'ConfigurationManager',
    'get_config',
]
