"""Offline-first job-posting normalization for the scout pipeline."""

from typing import Any
import os
import asyncio
import re
from datetime import datetime, timezone
from src.core.disclosed_pay import disclosed_pay
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from langchain_core.tools import tool
from dotenv import load_dotenv

from src.tools.base_tool import BaseTool
from src.tools.adzuna_quota import reserve_adzuna_hit
from src.tools.public_job_sources import (
    fetch_arbeitnow, fetch_ashby, fetch_greenhouse, fetch_jsearch, fetch_jooble,
    fetch_lever, fetch_remotive, fetch_usajobs, _configured_boards,
)


def normalize_postings(input_data: Any) -> list[dict[str, Any]]:
    """Normalize a provider response or a raw posting list without I/O."""
    if isinstance(input_data, dict):
        input_data = input_data.get("postings", [])
    if not isinstance(input_data, list):
        return []

    normalized: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_identities: set[tuple[str, str, str]] = set()
    for item in input_data:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        company = str(item.get("company") or "").strip()
        location = str(item.get("location") or "").strip()
        url = str(item.get("url") or "").strip()
        parsed_url = urlparse(url)
        if parsed_url.scheme not in {"http", "https"}:
            url = ""
        else:
            safe_query = urlencode([
                (key, value) for key, value in parse_qsl(parsed_url.query)
                if key.casefold() not in {"utm_source", "app_id", "app_key", "api_key", "token"}
            ])
            url = urlunparse(parsed_url._replace(
                scheme=parsed_url.scheme.casefold(),
                netloc=parsed_url.netloc.casefold(),
                path=parsed_url.path.rstrip("/"),
                query=safe_query,
                fragment="",
            ))
        identity = tuple(" ".join(value.casefold().split()) for value in
                         (title, company, location))
        description = str(item.get("description") or "").strip()
        if not title or (url and url in seen_urls) or identity in seen_identities:
            continue
        if url:
            seen_urls.add(url)
        else:
            seen_identities.add(identity)
        flag = str(item.get("salary_is_predicted", False)).strip().lower()
        predicted = flag not in {"0", "false", "none", ""}
        pay = {}
        if not predicted and item.get("salary_min") is None and item.get("salary_max") is None:
            pay = disclosed_pay(str(item.get("salary_text") or description))
        posted = item.get("posted_at")
        if isinstance(posted, (int, float)):
            try:
                posted = datetime.fromtimestamp(posted, timezone.utc).date().isoformat()
            except (OverflowError, OSError, ValueError):
                posted = None
        elif isinstance(posted, str):
            posted = posted[:10]
        normalized.append(
            {
                "title": title,
                "company": company or None,
                "location": location or None,
                "url": url or None,
                "description": description or None,
                "salary_min": item.get("salary_min"),
                "salary_max": item.get("salary_max"),
                "salary_is_predicted": predicted,
                "salary_currency": item.get("salary_currency", item.get("currency")),
                "salary_period": item.get("salary_period", "year"),
                "posted_at": posted,
                "salary_quote": item.get("salary_quote"),
                "salary_text": item.get("salary_text"),
                **pay,
                "source": item.get("source"),
            }
        )
    return normalized


@tool("search_job_postings")
async def search_job_postings(
    query: str, location: str, lookback_days: int = 30,
    work_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Search the configured public jobs source for a role and location."""
    kwargs = {"work_mode": work_mode} if work_mode else {}
    return await JobPostingsTool().fetch_live(query, location, lookback_days, **kwargs)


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
        self, query: str, location: str, lookback_days: int = 30,
        work_mode: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch eligible providers concurrently and keep partial successes."""
        load_dotenv()
        tasks = []
        names = []
        if os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"):
            tasks.append(self._fetch_adzuna(query, location, lookback_days))
            names.append("Adzuna")
        tasks.append(self._fetch_arbeitnow(query, location))
        names.append("Arbeitnow")
        if work_mode and work_mode.casefold() == "remote":
            tasks.append(fetch_remotive(query, location))
            names.append("Remotive")
        load_dotenv()
        if os.getenv("JOOBLE_API_KEY"):
            tasks.append(fetch_jooble(query, location))
            names.append("Jooble")
        if os.getenv("USAJOBS_API_KEY") and JobPostingsTool._is_us_location(location):
            tasks.append(fetch_usajobs(query, location))
            names.append("USAJOBS")
        if os.getenv("JSEARCH_API_KEY"):
            tasks.append(fetch_jsearch(query, location, lookback_days))
            names.append("JSearch")
        if _configured_boards("GREENHOUSE_BOARDS"):
            tasks.append(fetch_greenhouse(query, location))
            names.append("Greenhouse")
        if _configured_boards("LEVER_BOARDS"):
            tasks.append(fetch_lever(query, location))
            names.append("Lever")
        if _configured_boards("ASHBY_BOARDS"):
            tasks.append(fetch_ashby(query, location))
            names.append("Ashby")
        results = await asyncio.gather(*tasks, return_exceptions=True)
        postings: list[dict[str, Any]] = []
        errors = []
        for name, result in zip(names, results):
            if isinstance(result, list):
                postings.extend(result)
            elif isinstance(result, Exception):
                if isinstance(result, httpx.HTTPStatusError):
                    reason = f"HTTP {result.response.status_code}"
                elif isinstance(result, RuntimeError) and (
                    str(result).startswith("Adzuna returned HTTP ")
                    or str(result).startswith("Adzuna local quota guard")
                ):
                    reason = str(result)
                else:
                    reason = type(result).__name__
                errors.append(f"{name}: {reason}")
        if postings:
            return normalize_postings(postings)
        if errors:
            raise RuntimeError("Jobs API request failed: " + "; ".join(errors))
        return []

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
                        "where": self._adzuna_location(location, country),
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
                    "location": (
                        f"{(item.get('location') or {}).get('display_name') or ''}, "
                        f"{'UK' if country == 'gb' else country.upper()}"
                    ).strip(", "),
                    "url": item.get("redirect_url"),
                    "description": item.get("description"),
                    "posted_at": item.get("created", "")[:10] or None,
                    "salary_min": item.get("salary_min"),
                    "salary_max": item.get("salary_max"),
                    "salary_is_predicted": item.get("salary_is_predicted", False),
                    "salary_currency": currency,
                    "salary_period": "year",
                    "source": "adzuna",
                }
                for item in results
            ])
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Adzuna returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise RuntimeError(f"Adzuna request failed: {type(exc).__name__}") from exc

    async def _fetch_arbeitnow(self, query: str, location: str) -> list[dict[str, Any]]:
        """Compatibility wrapper for the documented no-key public feed."""
        try:
            return normalize_postings(await fetch_arbeitnow(query, location))
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise RuntimeError(f"Jobs API request failed: {type(exc).__name__}") from exc

    @staticmethod
    def _adzuna_location(location: str, country: str) -> str:
        """Use short country labels where Adzuna rejects long country names."""
        normalized = location.casefold().strip()
        country_locations = {
            "gb": {"united kingdom", "great britain", "england", "scotland", "wales"},
            "us": {"united states", "united states of america", "u.s.", "usa"},
        }
        if normalized in country_locations.get(country, set()):
            return {"gb": "UK", "us": "US"}.get(country, location)
        return location

    @staticmethod
    def _country_for_location(location: str) -> str:
        """Route common explicit regions; use the configured market otherwise."""
        place = location.casefold()
        markets = {
            "us": ("united states", "usa", "us", "u.s.", "america", "texas", "austin", "california", "new york", "seattle", "san francisco"),
            "in": ("india", "bangalore", "bengaluru", "hyderabad", "mumbai", "delhi", "pune"),
            "gb": ("united kingdom", "uk", "england", "london", "manchester", "birmingham"),
            "de": ("germany", "berlin", "munich", "hamburg"),
            "ca": ("canada", "toronto", "vancouver", "montreal"),
            "au": ("australia", "sydney", "melbourne"),
        }
        for code, names in markets.items():
            if any(re.search(rf"\b{re.escape(name)}(?!\w)", place) for name in names):
                return code
        return os.getenv("ADZUNA_COUNTRY", "gb").lower()

    @staticmethod
    def _is_us_location(location: str) -> bool:
        place = location.casefold()
        return any(value in place for value in (
            "united states", "usa", "us", "u.s.", "america", "texas", "austin", "california",
            "new york", "washington", "seattle", "chicago", "boston",
        ))
