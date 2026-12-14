from typing import Any

import httpx

from src.tools.base_tool import BaseTool


class WeatherTool(BaseTool):
    name = "weather"
    description = "Retrieves current weather forecast for a specified city."

    async def execute(self, input_data: Any) -> str:
        city = input_data.get("city", "") if isinstance(input_data, dict) else input_data
        city = str(city).strip()
        if not city:
            return "[Weather Error] A city is required."
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                geo = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city, "count": 1, "language": "en", "format": "json"},
                )
                geo.raise_for_status()
                places = geo.json().get("results", [])
                if not places:
                    return f"[Weather] No location found for '{city}'."
                place = places[0]
                forecast = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": place["latitude"],
                        "longitude": place["longitude"],
                        "current": "temperature_2m,wind_speed_10m,weather_code",
                        "timezone": "auto",
                    },
                )
                forecast.raise_for_status()
                current = forecast.json()["current"]
            return (
                f"[Weather] {place.get('name', city)}, {place.get('country', '')}: "
                f"{current['temperature_2m']} C, wind {current['wind_speed_10m']} km/h, "
                f"weather code {current['weather_code']}"
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            return f"[Weather Error] {type(exc).__name__}: weather provider failed."
