"""Offline-first job-posting normalization for the scout pipeline."""

from typing import Any
import os
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from langchain_core.tools import tool
from dotenv import load_dotenv

from src.tools.base_tool import BaseTool
from src.tools.adzuna_quota import reserve_adzuna_hit


def normalize_postings(input_data: Any) -> list[dict[str, Any]]:
    """Normalize a provider response or a raw posting list without I/O."""
    if isinstance(input_data, dict):
        input_data = input_data.get("postings", [])
    if not isinstance(input_data, list):
        return []

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in input_data:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        company = str(item.get("company", "")).strip()
        location = str(item.get("location", "")).strip()
        url = str(item.get("url", "")).strip()
        parsed_url = urlparse(url)
        if parsed_url.scheme not in {"http", "https"}:
            url = ""
        else:
            safe_query = urlencode([
                (key, value) for key, value in parse_qsl(parsed_url.query)
                if key.casefold() not in {"utm_source", "app_id", "app_key", "api_key", "token"}
            ])
            url = urlunparse(parsed_url._replace(query=safe_query))
        key = url or "|".join(
            (title.casefold(), company.casefold(), location.casefold())
        )
        if not title or key in seen:
            continue
        seen.add(key)
        normalized.append(
            {
                "title": title,
                "company": company or None,
                "location": location or None,
                "url": url or None,
                "description": str(item.get("description", "")).strip() or None,
                "salary_min": item.get("salary_min"),
                "salary_max": item.get("salary_max"),
                "salary_is_predicted": bool(item.get("salary_is_predicted", False)),
                "salary_currency": item.get("salary_currency", item.get("currency")),
                "salary_period": item.get("salary_period", "year"),
                "posted_at": item.get("posted_at"),
            }
        )
    return normalized


@tool("search_job_postings")
async def search_job_postings(
    query: str, location: str, lookback_days: int = 30
) -> list[dict[str, Any]]:
    """Search the configured public jobs source for a role and location."""
    return await JobPostingsTool().fetch_live(query, location, lookback_days)


def bind_job_tools(model: Any) -> Any:
    """Bind the jobs tool to any LangChain chat model supporting tool calls."""
    return model.bind_tools([search_job_postings], tool_choice="required")


class JobPostingsTool(BaseTool):
    name = "job_postings"
    description = "Normalizes and deduplicates a supplied list of job postings."

    async def execute(self, input_data: Any) -> list[dict[str, Any]]:
        if isinstance(input_data, dict) and not input_data.get("postings"):
            return await self.fetch_live(
                str(input_data.get("query", "")),
                str(input_data.get("location", "")),
            )
        return normalize_postings(input_data)

    async def fetch_live(
        self, query: str, location: str, lookback_days: int = 30
    ) -> list[dict[str, Any]]:
        """Fetch a public Arbeitnow feed when live mode is explicitly enabled."""
        load_dotenv()
        if os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"):
            return await self._fetch_adzuna(query, location, lookback_days)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    "https://www.arbeitnow.com/api/job-board-api"
                )
                response.raise_for_status()
            data = response.json().get("data", [])
            query_terms = query.casefold().split()
            location_term = location.casefold()
            selected = []
            for item in data:
                text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
                item_location = str(item.get("location", "")).casefold()
                if query_terms and not all(term in text for term in query_terms):
                    continue
                if location_term and location_term not in item_location:
                    continue
                selected.append(
                    {
                        "title": item.get("title"),
                        "company": item.get("company_name"),
                        "location": item.get("location"),
                        "url": item.get("url"),
                        "description": item.get("description"),
                        "posted_at": item.get("created_at"),
                    }
                )
            return normalize_postings(selected)
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise RuntimeError(f"Jobs API request failed: {type(exc).__name__}") from exc

    async def _fetch_adzuna(
        self, query: str, location: str, lookback_days: int
    ) -> list[dict[str, Any]]:
        country = self._country_for_location(location)
        configured_country = os.getenv("ADZUNA_COUNTRY", "gb").lower()
        country_currency = {
            "gb": "GBP", "us": "USD", "in": "INR", "de": "EUR",
            "ca": "CAD", "au": "AUD",
        }
        currency = (os.getenv("ADZUNA_CURRENCY", "GBP") if country == configured_country
                    else country_currency.get(country))
        if not country.isalpha() or len(country) != 2:
            raise ValueError("ADZUNA_COUNTRY must be a two-letter country code")
        reserve_adzuna_hit()
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
                    params={
                        "app_id": os.environ["ADZUNA_APP_ID"],
                        "app_key": os.environ["ADZUNA_APP_KEY"],
                        "what": query,
                        "where": location,
                        "max_days_old": lookback_days,
                        "results_per_page": 50,
                        "content-type": "application/json",
                    },
                )
                response.raise_for_status()
                results = response.json().get("results", [])
            return normalize_postings([
                {
                    "title": item.get("title"),
                    "company": (item.get("company") or {}).get("display_name"),
                    "location": (item.get("location") or {}).get("display_name"),
                    "url": item.get("redirect_url"),
                    "description": item.get("description"),
                    "posted_at": item.get("created", "")[:10] or None,
                    "salary_min": item.get("salary_min"),
                    "salary_max": item.get("salary_max"),
                    "salary_is_predicted": item.get("salary_is_predicted", False),
                    "salary_currency": currency,
                    "salary_period": "year",
                }
                for item in results
            ])
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Adzuna returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise RuntimeError(f"Adzuna request failed: {type(exc).__name__}") from exc

    @staticmethod
    def _country_for_location(location: str) -> str:
        """Route common explicit regions; use the configured market otherwise."""
        place = location.casefold()
        markets = {
            "us": ("united states", "usa", "texas", "austin", "california", "new york", "seattle", "san francisco"),
            "in": ("india", "bangalore", "bengaluru", "hyderabad", "mumbai", "delhi", "pune"),
            "gb": ("united kingdom", "uk", "england", "london", "manchester", "birmingham"),
            "de": ("germany", "berlin", "munich", "hamburg"),
            "ca": ("canada", "toronto", "vancouver", "montreal"),
            "au": ("australia", "sydney", "melbourne"),
        }
        for code, names in markets.items():
            if any(name == place or name in place for name in names):
                return code
        return os.getenv("ADZUNA_COUNTRY", "gb").lower()
