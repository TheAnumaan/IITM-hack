"""
Financial Data Fetchers

Production-ready fetchers for market data:
- Alpha Vantage - Stocks, forex, crypto
- Finnhub - Real-time market data
- CoinGecko - Cryptocurrency data (free, no API key)
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from enum import Enum
import logging

from .base import DataFetcher, FetchResult, DataSource, DataAggregator

logger = logging.getLogger(__name__)


class TimeInterval(Enum):
    """Time intervals for market data."""
    MINUTE_1 = "1min"
    MINUTE_5 = "5min"
    MINUTE_15 = "15min"
    MINUTE_30 = "30min"
    HOUR_1 = "60min"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass
class StockQuote:
    """Standardized stock quote format."""
    symbol: str
    name: Optional[str]
    price: float
    change: float
    change_percent: float
    volume: int
    high: float
    low: float
    open: float
    previous_close: float
    market_cap: Optional[float]
    timestamp: datetime
    source: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "price": self.price,
            "change": self.change,
            "change_percent": self.change_percent,
            "volume": self.volume,
            "high": self.high,
            "low": self.low,
            "open": self.open,
            "previous_close": self.previous_close,
            "market_cap": self.market_cap,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        direction = "up" if self.change >= 0 else "down"
        return (
            f"{self.symbol} ({self.name or 'Stock'}) is trading at ${self.price:.2f}, "
            f"{direction} {abs(self.change_percent):.2f}% with volume of {self.volume:,}"
        )


@dataclass
class CryptoQuote:
    """Standardized cryptocurrency quote."""
    symbol: str
    name: str
    price_usd: float
    price_btc: Optional[float]
    change_24h: float
    change_7d: Optional[float]
    volume_24h: float
    market_cap: float
    rank: int
    timestamp: datetime
    source: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "price_usd": self.price_usd,
            "price_btc": self.price_btc,
            "change_24h": self.change_24h,
            "change_7d": self.change_7d,
            "volume_24h": self.volume_24h,
            "market_cap": self.market_cap,
            "rank": self.rank,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
        }


class AlphaVantageFetcher(DataFetcher):
    """
    Fetcher for Alpha Vantage API.
    
    Features:
    - Real-time and historical stock quotes
    - Forex rates
    - Crypto prices
    - Technical indicators
    
    Free tier: 5 API calls/minute, 500 calls/day
    """
    
    source_name = "alpha_vantage"
    data_type = DataSource.FINANCIAL
    BASE_URL = "https://www.alphavantage.co/query"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=0.08,  # ~5/minute
            cache_ttl=60,     # 1 minute for real-time data
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        symbol: str,
        data_type: str = "quote",
        interval: Optional[str] = None,
        **kwargs
    ) -> FetchResult:
        """
        Fetch market data.
        
        Args:
            symbol: Stock/crypto symbol (e.g., "AAPL", "BTC")
            data_type: quote, intraday, daily, forex, crypto
            interval: For intraday: 1min, 5min, 15min, 30min, 60min
        """
        params = {
            "apikey": self.api_key,
            "symbol": symbol.upper(),
        }
        
        if data_type == "quote":
            params["function"] = "GLOBAL_QUOTE"
        elif data_type == "intraday":
            params["function"] = "TIME_SERIES_INTRADAY"
            params["interval"] = interval or "5min"
            params["outputsize"] = "compact"
        elif data_type == "daily":
            params["function"] = "TIME_SERIES_DAILY"
            params["outputsize"] = "compact"
        elif data_type == "forex":
            from_currency, to_currency = symbol.split("/") if "/" in symbol else (symbol, "USD")
            params["function"] = "CURRENCY_EXCHANGE_RATE"
            params["from_currency"] = from_currency
            params["to_currency"] = to_currency
            del params["symbol"]
        elif data_type == "crypto":
            params["function"] = "CURRENCY_EXCHANGE_RATE"
            params["from_currency"] = symbol
            params["to_currency"] = "USD"
            del params["symbol"]
        else:
            params["function"] = "GLOBAL_QUOTE"
        
        result = await self._make_request(self.BASE_URL, params=params)
        
        if result.success:
            parsed = self._parse_response(result.data, data_type, symbol)
            return FetchResult(
                success=parsed is not None,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"symbol": symbol, "data_type": data_type},
                error="Failed to parse response" if parsed is None else None,
            )
        
        return result
    
    def _parse_response(self, data: Dict, data_type: str, symbol: str) -> Optional[Dict]:
        """Parse Alpha Vantage response."""
        try:
            if "Error Message" in data:
                logger.error(f"Alpha Vantage error: {data['Error Message']}")
                return None
            
            if data_type == "quote" and "Global Quote" in data:
                quote = data["Global Quote"]
                return StockQuote(
                    symbol=quote.get("01. symbol", symbol),
                    name=None,
                    price=float(quote.get("05. price", 0)),
                    change=float(quote.get("09. change", 0)),
                    change_percent=float(quote.get("10. change percent", "0%").rstrip("%")),
                    volume=int(quote.get("06. volume", 0)),
                    high=float(quote.get("03. high", 0)),
                    low=float(quote.get("04. low", 0)),
                    open=float(quote.get("02. open", 0)),
                    previous_close=float(quote.get("08. previous close", 0)),
                    market_cap=None,
                    timestamp=datetime.now(),
                    source=self.source_name,
                ).to_dict()
            
            elif data_type in ["intraday", "daily"]:
                time_series_key = [k for k in data.keys() if "Time Series" in k]
                if time_series_key:
                    series = data[time_series_key[0]]
                    # Return latest N entries
                    return {
                        "symbol": symbol,
                        "data": [
                            {
                                "timestamp": ts,
                                "open": float(vals["1. open"]),
                                "high": float(vals["2. high"]),
                                "low": float(vals["3. low"]),
                                "close": float(vals["4. close"]),
                                "volume": int(vals["5. volume"]),
                            }
                            for ts, vals in list(series.items())[:100]
                        ]
                    }
            
            elif data_type in ["forex", "crypto"]:
                if "Realtime Currency Exchange Rate" in data:
                    rate = data["Realtime Currency Exchange Rate"]
                    return {
                        "from": rate.get("1. From_Currency Code"),
                        "to": rate.get("3. To_Currency Code"),
                        "rate": float(rate.get("5. Exchange Rate", 0)),
                        "timestamp": rate.get("6. Last Refreshed"),
                    }
            
            return data
        
        except Exception as e:
            logger.error(f"Failed to parse Alpha Vantage response: {e}")
            return None
    
    async def get_stock_quote(self, symbol: str) -> FetchResult:
        """Convenience method for stock quotes."""
        return await self.fetch(symbol, data_type="quote")
    
    async def get_crypto_price(self, symbol: str) -> FetchResult:
        """Convenience method for crypto prices."""
        return await self.fetch(symbol, data_type="crypto")
    
    async def get_forex_rate(self, from_currency: str, to_currency: str) -> FetchResult:
        """Convenience method for forex rates."""
        return await self.fetch(f"{from_currency}/{to_currency}", data_type="forex")


class FinnhubFetcher(DataFetcher):
    """
    Fetcher for Finnhub API.
    
    Features:
    - Real-time quotes
    - Company profiles
    - Market news
    - Earnings calendar
    - Technical indicators
    
    Free tier: 60 API calls/minute
    """
    
    source_name = "finnhub"
    data_type = DataSource.FINANCIAL
    BASE_URL = "https://finnhub.io/api/v1"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=1.0,   # 60/minute
            cache_ttl=30,     # 30 seconds for real-time
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        symbol: Optional[str] = None,
        endpoint: str = "quote",
        **kwargs
    ) -> FetchResult:
        """
        Fetch data from Finnhub.
        
        Args:
            symbol: Stock symbol
            endpoint: quote, profile, news, earnings, metrics
        """
        params = {"token": self.api_key}
        
        if endpoint == "quote" and symbol:
            url = f"{self.BASE_URL}/quote"
            params["symbol"] = symbol.upper()
        
        elif endpoint == "profile" and symbol:
            url = f"{self.BASE_URL}/stock/profile2"
            params["symbol"] = symbol.upper()
        
        elif endpoint == "news":
            url = f"{self.BASE_URL}/news"
            params["category"] = kwargs.get("category", "general")
        
        elif endpoint == "company_news" and symbol:
            url = f"{self.BASE_URL}/company-news"
            params["symbol"] = symbol.upper()
            today = datetime.now()
            params["from"] = (today - timedelta(days=7)).strftime("%Y-%m-%d")
            params["to"] = today.strftime("%Y-%m-%d")
        
        elif endpoint == "earnings":
            url = f"{self.BASE_URL}/calendar/earnings"
            today = datetime.now()
            params["from"] = today.strftime("%Y-%m-%d")
            params["to"] = (today + timedelta(days=7)).strftime("%Y-%m-%d")
        
        elif endpoint == "metrics" and symbol:
            url = f"{self.BASE_URL}/stock/metric"
            params["symbol"] = symbol.upper()
            params["metric"] = "all"
        
        else:
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Invalid endpoint: {endpoint}",
            )
        
        result = await self._make_request(url, params=params)
        
        if result.success:
            parsed = self._parse_response(result.data, endpoint, symbol)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"endpoint": endpoint, "symbol": symbol},
            )
        
        return result
    
    def _parse_response(self, data: Dict, endpoint: str, symbol: Optional[str]) -> Any:
        """Parse Finnhub response."""
        if endpoint == "quote" and isinstance(data, dict):
            return StockQuote(
                symbol=symbol or "",
                name=None,
                price=data.get("c", 0),  # Current price
                change=data.get("d", 0),  # Change
                change_percent=data.get("dp", 0),  # Change percent
                volume=0,
                high=data.get("h", 0),  # High
                low=data.get("l", 0),   # Low
                open=data.get("o", 0),  # Open
                previous_close=data.get("pc", 0),  # Previous close
                market_cap=None,
                timestamp=datetime.fromtimestamp(data.get("t", 0)),
                source=self.source_name,
            ).to_dict()
        
        elif endpoint == "profile":
            return {
                "symbol": data.get("ticker"),
                "name": data.get("name"),
                "industry": data.get("finnhubIndustry"),
                "country": data.get("country"),
                "market_cap": data.get("marketCapitalization"),
                "ipo_date": data.get("ipo"),
                "website": data.get("weburl"),
                "logo": data.get("logo"),
            }
        
        return data
    
    async def get_quote(self, symbol: str) -> FetchResult:
        """Get real-time quote."""
        return await self.fetch(symbol=symbol, endpoint="quote")
    
    async def get_company_profile(self, symbol: str) -> FetchResult:
        """Get company profile."""
        return await self.fetch(symbol=symbol, endpoint="profile")
    
    async def get_market_news(self) -> FetchResult:
        """Get general market news."""
        return await self.fetch(endpoint="news")
    
    async def get_company_news(self, symbol: str) -> FetchResult:
        """Get news for a specific company."""
        return await self.fetch(symbol=symbol, endpoint="company_news")


class CryptoFetcher(DataFetcher):
    """
    Fetcher for CoinGecko API.
    
    Free, no API key required.
    Rate limit: 10-30 calls/minute
    """
    
    source_name = "coingecko"
    data_type = DataSource.FINANCIAL
    BASE_URL = "https://api.coingecko.com/api/v3"
    
    def __init__(self, **kwargs):
        super().__init__(
            rate_limit=0.5,   # Conservative rate limit
            cache_ttl=60,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return True  # No API key required
    
    async def fetch(
        self,
        endpoint: str = "prices",
        coin_ids: Optional[List[str]] = None,
        vs_currency: str = "usd",
        **kwargs
    ) -> FetchResult:
        """
        Fetch cryptocurrency data.
        
        Args:
            endpoint: prices, markets, coin, trending, global
            coin_ids: List of coin IDs (e.g., ["bitcoin", "ethereum"])
            vs_currency: Currency to compare against
        """
        if endpoint == "prices":
            # Simple price for multiple coins
            url = f"{self.BASE_URL}/simple/price"
            params = {
                "ids": ",".join(coin_ids or ["bitcoin", "ethereum"]),
                "vs_currencies": vs_currency,
                "include_24hr_change": "true",
                "include_24hr_vol": "true",
                "include_market_cap": "true",
            }
        
        elif endpoint == "markets":
            # Detailed market data
            url = f"{self.BASE_URL}/coins/markets"
            params = {
                "vs_currency": vs_currency,
                "order": "market_cap_desc",
                "per_page": kwargs.get("per_page", 50),
                "page": kwargs.get("page", 1),
                "sparkline": "false",
                "price_change_percentage": "24h,7d",
            }
            if coin_ids:
                params["ids"] = ",".join(coin_ids)
        
        elif endpoint == "coin" and coin_ids:
            # Detailed coin data
            coin_id = coin_ids[0] if isinstance(coin_ids, list) else coin_ids
            url = f"{self.BASE_URL}/coins/{coin_id}"
            params = {
                "localization": "false",
                "tickers": "false",
                "community_data": "false",
                "developer_data": "false",
            }
        
        elif endpoint == "trending":
            # Trending coins
            url = f"{self.BASE_URL}/search/trending"
            params = {}
        
        elif endpoint == "global":
            # Global market data
            url = f"{self.BASE_URL}/global"
            params = {}
        
        else:
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error=f"Invalid endpoint: {endpoint}",
            )
        
        result = await self._make_request(url, params=params)
        
        if result.success:
            parsed = self._parse_response(result.data, endpoint, vs_currency)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"endpoint": endpoint, "currency": vs_currency},
            )
        
        return result
    
    def _parse_response(self, data: Any, endpoint: str, vs_currency: str) -> Any:
        """Parse CoinGecko response."""
        if endpoint == "prices":
            return [
                {
                    "coin_id": coin_id,
                    "price": prices.get(vs_currency),
                    "market_cap": prices.get(f"{vs_currency}_market_cap"),
                    "volume_24h": prices.get(f"{vs_currency}_24h_vol"),
                    "change_24h": prices.get(f"{vs_currency}_24h_change"),
                }
                for coin_id, prices in data.items()
            ]
        
        elif endpoint == "markets":
            return [
                CryptoQuote(
                    symbol=coin.get("symbol", "").upper(),
                    name=coin.get("name"),
                    price_usd=coin.get("current_price", 0),
                    price_btc=None,
                    change_24h=coin.get("price_change_percentage_24h", 0),
                    change_7d=coin.get("price_change_percentage_7d_in_currency"),
                    volume_24h=coin.get("total_volume", 0),
                    market_cap=coin.get("market_cap", 0),
                    rank=coin.get("market_cap_rank", 0),
                    timestamp=datetime.now(),
                    source=self.source_name,
                ).to_dict()
                for coin in data
            ]
        
        elif endpoint == "trending":
            return [
                {
                    "rank": item["item"]["score"] + 1,
                    "coin_id": item["item"]["id"],
                    "name": item["item"]["name"],
                    "symbol": item["item"]["symbol"],
                    "market_cap_rank": item["item"]["market_cap_rank"],
                }
                for item in data.get("coins", [])
            ]
        
        elif endpoint == "global":
            global_data = data.get("data", {})
            return {
                "total_market_cap_usd": global_data.get("total_market_cap", {}).get("usd"),
                "total_volume_24h_usd": global_data.get("total_volume", {}).get("usd"),
                "bitcoin_dominance": global_data.get("market_cap_percentage", {}).get("btc"),
                "active_cryptocurrencies": global_data.get("active_cryptocurrencies"),
                "markets": global_data.get("markets"),
            }
        
        return data
    
    async def get_top_coins(self, limit: int = 20) -> FetchResult:
        """Get top cryptocurrencies by market cap."""
        return await self.fetch(endpoint="markets", per_page=limit)
    
    async def get_coin_prices(self, coins: List[str]) -> FetchResult:
        """Get prices for specific coins."""
        return await self.fetch(endpoint="prices", coin_ids=coins)
    
    async def get_trending(self) -> FetchResult:
        """Get trending cryptocurrencies."""
        return await self.fetch(endpoint="trending")
    
    async def get_global_stats(self) -> FetchResult:
        """Get global crypto market stats."""
        return await self.fetch(endpoint="global")


class MarketDataAggregator(DataAggregator):
    """
    Aggregates market data from multiple sources.
    """
    
    def __init__(
        self,
        alpha_vantage_key: Optional[str] = None,
        finnhub_key: Optional[str] = None,
    ):
        fetchers = []
        
        if alpha_vantage_key:
            fetchers.append(AlphaVantageFetcher(api_key=alpha_vantage_key))
        
        if finnhub_key:
            fetchers.append(FinnhubFetcher(api_key=finnhub_key))
        
        # CoinGecko doesn't require API key
        fetchers.append(CryptoFetcher())
        
        super().__init__(fetchers)
    
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge market data from multiple sources."""
        merged_data = {
            "stocks": [],
            "crypto": [],
            "sources": [],
        }
        
        for result in results:
            if result.success:
                merged_data["sources"].append(result.source)
                
                if result.source == "coingecko":
                    if isinstance(result.data, list):
                        merged_data["crypto"].extend(result.data)
                else:
                    if isinstance(result.data, dict):
                        merged_data["stocks"].append(result.data)
                    elif isinstance(result.data, list):
                        merged_data["stocks"].extend(result.data)
        
        return FetchResult(
            success=bool(merged_data["stocks"] or merged_data["crypto"]),
            source="market_aggregator",
            data_type=DataSource.FINANCIAL,
            data=merged_data,
            metadata={"sources_used": merged_data["sources"]},
        )
    
    async def get_market_overview(self) -> FetchResult:
        """Get a comprehensive market overview."""
        tasks = []
        
        for fetcher in self.fetchers:
            if isinstance(fetcher, CryptoFetcher):
                tasks.append(fetcher.get_top_coins(10))
                tasks.append(fetcher.get_global_stats())
            elif isinstance(fetcher, FinnhubFetcher):
                tasks.append(fetcher.get_market_news())
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        processed = [r for r in results if isinstance(r, FetchResult)]
        
        return self.merge_results(processed)
