import os
from typing import Any

import httpx
from dotenv import load_dotenv

from src.tools.base_tool import BaseTool


class WebSearchTool(BaseTool):
    name = "web_search"
    description = "Searches the web for real-time information."

    async def execute(self, input_data: Any) -> str:
        load_dotenv()
        query = input_data.get("query", "") if isinstance(input_data, dict) else input_data
        query = str(query).strip()
        if not query:
            return "[WebSearch Error] A non-empty query is required."
        api_key = os.getenv("WEB_SEARCH_API_KEY", "").strip()
        if not api_key:
            return "[WebSearch Unavailable] WEB_SEARCH_API_KEY is not configured."
        endpoint = os.getenv(
            "WEB_SEARCH_ENDPOINT", "https://api.bing.microsoft.com/v7.0/search"
        )
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    endpoint,
                    headers={"Ocp-Apim-Subscription-Key": api_key},
                    params={"q": query, "count": 5, "responseFilter": "Webpages"},
                )
                response.raise_for_status()
                items = response.json().get("webPages", {}).get("value", [])
            if not items:
                return f"[WebSearch Result] No results found for '{query}'."
            lines = [f"[WebSearch Result] Results for '{query}':"]
            lines.extend(
                f"{index}. {item.get('name', 'Untitled')} — {item.get('snippet', '')} "
                f"({item.get('url', '')})"
                for index, item in enumerate(items[:5], 1)
            )
            return "\n".join(lines)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            return f"[WebSearch Error] {type(exc).__name__}: search provider failed."
