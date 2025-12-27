"""
Weather Data Fetchers

Production-ready fetchers for weather data:
- OpenWeatherMap - Current weather and forecasts
- WeatherAPI - Weather with air quality
"""

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import logging

from .base import DataFetcher, FetchResult, DataSource, DataAggregator

logger = logging.getLogger(__name__)


@dataclass
class WeatherData:
    """Standardized weather data format."""
    location: str
    country: str
    latitude: float
    longitude: float
    temperature_c: float
    temperature_f: float
    feels_like_c: float
    humidity: int
    pressure: float
    wind_speed_kmh: float
    wind_direction: str
    conditions: str
    description: str
    icon: Optional[str]
    visibility_km: float
    uv_index: Optional[float]
    timestamp: datetime
    source: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "location": self.location,
            "country": self.country,
            "coordinates": {"lat": self.latitude, "lon": self.longitude},
            "temperature": {"celsius": self.temperature_c, "fahrenheit": self.temperature_f},
            "feels_like_c": self.feels_like_c,
            "humidity": self.humidity,
            "pressure": self.pressure,
            "wind": {"speed_kmh": self.wind_speed_kmh, "direction": self.wind_direction},
            "conditions": self.conditions,
            "description": self.description,
            "icon": self.icon,
            "visibility_km": self.visibility_km,
            "uv_index": self.uv_index,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
        }
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        return (
            f"Weather in {self.location}, {self.country}: {self.description}. "
            f"Temperature: {self.temperature_c}°C ({self.temperature_f}°F), "
            f"Humidity: {self.humidity}%, Wind: {self.wind_speed_kmh} km/h {self.wind_direction}"
        )


@dataclass
class ForecastData:
    """Weather forecast data."""
    location: str
    forecasts: List[Dict]
    source: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "location": self.location,
            "forecasts": self.forecasts,
            "source": self.source,
        }


class OpenWeatherMapFetcher(DataFetcher):
    """
    Fetcher for OpenWeatherMap API.
    
    Features:
    - Current weather
    - 5-day forecast
    - Weather alerts
    - Air pollution data
    
    Free tier: 60 calls/minute, 1M calls/month
    """
    
    source_name = "openweathermap"
    data_type = DataSource.WEATHER
    BASE_URL = "https://api.openweathermap.org/data/2.5"
    GEO_URL = "https://api.openweathermap.org/geo/1.0"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=1.0,    # 60/minute
            cache_ttl=600,     # 10 minutes
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        location: Optional[str] = None,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        endpoint: str = "current",
        units: str = "metric",
        **kwargs
    ) -> FetchResult:
        """
        Fetch weather data.
        
        Args:
            location: City name (e.g., "London", "New York,US")
            lat, lon: Coordinates (alternative to location)
            endpoint: current, forecast, air_pollution
            units: metric, imperial, standard
        """
        params = {
            "appid": self.api_key,
            "units": units,
        }
        
        # Handle location
        if lat is not None and lon is not None:
            params["lat"] = lat
            params["lon"] = lon
        elif location:
            # Get coordinates from location
            geo_result = await self._geocode(location)
            if not geo_result:
                return FetchResult(
                    success=False,
                    source=self.source_name,
                    data_type=self.data_type,
                    data=None,
                    error=f"Could not find location: {location}",
                )
            params["lat"] = geo_result["lat"]
            params["lon"] = geo_result["lon"]
        else:
            return FetchResult(
                success=False,
                source=self.source_name,
                data_type=self.data_type,
                data=None,
                error="Either location or lat/lon required",
            )
        
        # Select endpoint
        if endpoint == "current":
            url = f"{self.BASE_URL}/weather"
        elif endpoint == "forecast":
            url = f"{self.BASE_URL}/forecast"
        elif endpoint == "air_pollution":
            url = f"{self.BASE_URL}/air_pollution"
        else:
            url = f"{self.BASE_URL}/weather"
        
        result = await self._make_request(url, params=params)
        
        if result.success:
            parsed = self._parse_response(result.data, endpoint, units)
            return FetchResult(
                success=True,
                source=self.source_name,
                data_type=self.data_type,
                data=parsed,
                cached=result.cached,
                cache_age_seconds=result.cache_age_seconds,
                request_duration_ms=result.request_duration_ms,
                metadata={"location": location, "endpoint": endpoint},
            )
        
        return result
    
    async def _geocode(self, location: str) -> Optional[Dict]:
        """Convert location name to coordinates."""
        url = f"{self.GEO_URL}/direct"
        params = {
            "q": location,
            "limit": 1,
            "appid": self.api_key,
        }
        
        result = await self._make_request(url, params=params)
        
        if result.success and result.data:
            loc = result.data[0]
            return {
                "lat": loc["lat"],
                "lon": loc["lon"],
                "name": loc.get("name"),
                "country": loc.get("country"),
            }
        
        return None
    
    def _parse_response(self, data: Dict, endpoint: str, units: str) -> Any:
        """Parse OpenWeatherMap response."""
        if endpoint == "current":
            temp_unit = "celsius" if units == "metric" else "fahrenheit"
            temp = data.get("main", {}).get("temp", 0)
            
            # Convert to both units
            if units == "metric":
                temp_c = temp
                temp_f = temp * 9/5 + 32
            else:
                temp_f = temp
                temp_c = (temp - 32) * 5/9
            
            weather = data.get("weather", [{}])[0]
            wind = data.get("wind", {})
            
            # Wind direction from degrees
            deg = wind.get("deg", 0)
            directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
            wind_dir = directions[int((deg + 22.5) / 45) % 8]
            
            return WeatherData(
                location=data.get("name", "Unknown"),
                country=data.get("sys", {}).get("country", ""),
                latitude=data.get("coord", {}).get("lat", 0),
                longitude=data.get("coord", {}).get("lon", 0),
                temperature_c=round(temp_c, 1),
                temperature_f=round(temp_f, 1),
                feels_like_c=round(data.get("main", {}).get("feels_like", 0) if units == "metric" else (data.get("main", {}).get("feels_like", 0) - 32) * 5/9, 1),
                humidity=data.get("main", {}).get("humidity", 0),
                pressure=data.get("main", {}).get("pressure", 0),
                wind_speed_kmh=round(wind.get("speed", 0) * 3.6 if units == "metric" else wind.get("speed", 0) * 1.609, 1),
                wind_direction=wind_dir,
                conditions=weather.get("main", ""),
                description=weather.get("description", ""),
                icon=weather.get("icon"),
                visibility_km=round(data.get("visibility", 0) / 1000, 1),
                uv_index=None,
                timestamp=datetime.now(),
                source=self.source_name,
            ).to_dict()
        
        elif endpoint == "forecast":
            forecasts = []
            for item in data.get("list", []):
                weather = item.get("weather", [{}])[0]
                forecasts.append({
                    "datetime": item.get("dt_txt"),
                    "temperature_c": item.get("main", {}).get("temp"),
                    "feels_like_c": item.get("main", {}).get("feels_like"),
                    "humidity": item.get("main", {}).get("humidity"),
                    "conditions": weather.get("main"),
                    "description": weather.get("description"),
                    "wind_speed_kmh": round(item.get("wind", {}).get("speed", 0) * 3.6, 1),
                    "precipitation_prob": item.get("pop", 0) * 100,
                })
            
            return ForecastData(
                location=data.get("city", {}).get("name", "Unknown"),
                forecasts=forecasts,
                source=self.source_name,
            ).to_dict()
        
        elif endpoint == "air_pollution":
            aqi_list = data.get("list", [{}])
            if aqi_list:
                aqi_data = aqi_list[0]
                components = aqi_data.get("components", {})
                return {
                    "aqi": aqi_data.get("main", {}).get("aqi"),
                    "components": {
                        "co": components.get("co"),
                        "no2": components.get("no2"),
                        "o3": components.get("o3"),
                        "pm2_5": components.get("pm2_5"),
                        "pm10": components.get("pm10"),
                    },
                    "source": self.source_name,
                }
        
        return data
    
    async def get_current_weather(self, location: str) -> FetchResult:
        """Get current weather for a location."""
        return await self.fetch(location=location, endpoint="current")
    
    async def get_forecast(self, location: str) -> FetchResult:
        """Get 5-day forecast for a location."""
        return await self.fetch(location=location, endpoint="forecast")
    
    async def get_air_quality(self, location: str) -> FetchResult:
        """Get air quality data for a location."""
        return await self.fetch(location=location, endpoint="air_pollution")


class WeatherAPIFetcher(DataFetcher):
    """
    Fetcher for WeatherAPI.com
    
    Features:
    - Current weather
    - Forecast up to 14 days
    - Historical weather
    - Astronomy data
    - Air quality
    
    Free tier: 1M calls/month
    """
    
    source_name = "weatherapi"
    data_type = DataSource.WEATHER
    BASE_URL = "https://api.weatherapi.com/v1"
    
    def __init__(self, api_key: str, **kwargs):
        super().__init__(
            api_key=api_key,
            rate_limit=1.0,
            cache_ttl=600,
            **kwargs
        )
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    async def fetch(
        self,
        location: str,
        endpoint: str = "current",
        days: int = 3,
        aqi: bool = True,
        **kwargs
    ) -> FetchResult:
        """
        Fetch weather data.
        
        Args:
            location: City name, coordinates, IP, or zip code
            endpoint: current, forecast, search, astronomy
            days: Forecast days (1-14)
            aqi: Include air quality data
        """
        params = {
            "key": self.api_key,
            "q": location,
            "aqi": "yes" if aqi else "no",
        }
        
        if endpoint == "current":
            url = f"{self.BASE_URL}/current.json"
        elif endpoint == "forecast":
            url = f"{self.BASE_URL}/forecast.json"
            params["days"] = min(days, 14)
        elif endpoint == "search":
            url = f"{self.BASE_URL}/search.json"
        elif endpoint == "astronomy":
            url = f"{self.BASE_URL}/astronomy.json"
        else:
            url = f"{self.BASE_URL}/current.json"
        
        result = await self._make_request(url, params=params)
        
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
                metadata={"location": location, "endpoint": endpoint},
            )
        
        return result
    
    def _parse_response(self, data: Dict, endpoint: str) -> Any:
        """Parse WeatherAPI response."""
        if endpoint in ["current", "forecast"]:
            loc = data.get("location", {})
            current = data.get("current", {})
            condition = current.get("condition", {})
            
            weather = WeatherData(
                location=loc.get("name", "Unknown"),
                country=loc.get("country", ""),
                latitude=loc.get("lat", 0),
                longitude=loc.get("lon", 0),
                temperature_c=current.get("temp_c", 0),
                temperature_f=current.get("temp_f", 0),
                feels_like_c=current.get("feelslike_c", 0),
                humidity=current.get("humidity", 0),
                pressure=current.get("pressure_mb", 0),
                wind_speed_kmh=current.get("wind_kph", 0),
                wind_direction=current.get("wind_dir", ""),
                conditions=condition.get("text", ""),
                description=condition.get("text", ""),
                icon=condition.get("icon"),
                visibility_km=current.get("vis_km", 0),
                uv_index=current.get("uv"),
                timestamp=datetime.now(),
                source=self.source_name,
            ).to_dict()
            
            # Add air quality if available
            air_quality = current.get("air_quality")
            if air_quality:
                weather["air_quality"] = {
                    "us_epa_index": air_quality.get("us-epa-index"),
                    "pm2_5": air_quality.get("pm2_5"),
                    "pm10": air_quality.get("pm10"),
                    "o3": air_quality.get("o3"),
                    "no2": air_quality.get("no2"),
                    "co": air_quality.get("co"),
                }
            
            # Add forecast if available
            if endpoint == "forecast" and "forecast" in data:
                forecast_days = data["forecast"].get("forecastday", [])
                weather["forecast"] = [
                    {
                        "date": day.get("date"),
                        "max_temp_c": day.get("day", {}).get("maxtemp_c"),
                        "min_temp_c": day.get("day", {}).get("mintemp_c"),
                        "avg_temp_c": day.get("day", {}).get("avgtemp_c"),
                        "condition": day.get("day", {}).get("condition", {}).get("text"),
                        "chance_of_rain": day.get("day", {}).get("daily_chance_of_rain"),
                        "uv_index": day.get("day", {}).get("uv"),
                    }
                    for day in forecast_days
                ]
            
            return weather
        
        elif endpoint == "search":
            return [
                {
                    "name": loc.get("name"),
                    "region": loc.get("region"),
                    "country": loc.get("country"),
                    "lat": loc.get("lat"),
                    "lon": loc.get("lon"),
                }
                for loc in data
            ]
        
        elif endpoint == "astronomy":
            loc = data.get("location", {})
            astro = data.get("astronomy", {}).get("astro", {})
            return {
                "location": loc.get("name"),
                "sunrise": astro.get("sunrise"),
                "sunset": astro.get("sunset"),
                "moonrise": astro.get("moonrise"),
                "moonset": astro.get("moonset"),
                "moon_phase": astro.get("moon_phase"),
                "moon_illumination": astro.get("moon_illumination"),
            }
        
        return data
    
    async def get_current_weather(self, location: str) -> FetchResult:
        """Get current weather."""
        return await self.fetch(location=location, endpoint="current")
    
    async def get_forecast(self, location: str, days: int = 7) -> FetchResult:
        """Get weather forecast."""
        return await self.fetch(location=location, endpoint="forecast", days=days)


class WeatherAggregator(DataAggregator):
    """Aggregates weather data from multiple sources."""
    
    def __init__(
        self,
        openweathermap_key: Optional[str] = None,
        weatherapi_key: Optional[str] = None,
    ):
        fetchers = []
        
        if openweathermap_key:
            fetchers.append(OpenWeatherMapFetcher(api_key=openweathermap_key))
        
        if weatherapi_key:
            fetchers.append(WeatherAPIFetcher(api_key=weatherapi_key))
        
        super().__init__(fetchers)
    
    def merge_results(self, results: List[FetchResult]) -> FetchResult:
        """Merge weather data, preferring more complete data."""
        best_result = None
        
        for result in results:
            if result.success:
                if best_result is None:
                    best_result = result
                # Prefer result with more data (e.g., has air quality)
                elif isinstance(result.data, dict):
                    if result.data.get("air_quality") or result.data.get("uv_index"):
                        best_result = result
        
        if best_result:
            return best_result
        
        return FetchResult(
            success=False,
            source="weather_aggregator",
            data_type=DataSource.WEATHER,
            data=None,
            error="No weather data available",
        )
    
    async def get_complete_weather(self, location: str) -> FetchResult:
        """Get comprehensive weather data from all sources."""
        return await self.fetch_merged(location=location, endpoint="current")
