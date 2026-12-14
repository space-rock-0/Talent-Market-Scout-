"""Policy-bound, no-key public job feeds.

Rules:
* Use only documented JSON APIs; never scrape HTML job pages.
* Arbeitnow is eligible for every live search.
* Remotive is eligible only when the requested work mode is remote.
* A provider timeout or error is isolated and must not discard other sources.
* Preserve the provider name so downstream briefs can show provenance.
"""

import asyncio
import json
import os
import re
from typing import Any

import httpx

from src.tools.base_tool import BaseTool
from dotenv import load_dotenv


def _is_us_location(location: str) -> bool:
    place = location.casefold()
    return any(value in place for value in (
        "united states", "usa", "us", "u.s.", "america", "texas", "austin", "california",
        "new york", "washington", "seattle", "chicago", "boston",
    ))


def _location_matches(requested: str, returned: str) -> bool:
    """Match whole location labels; never treat ``us`` as a substring."""
    requested = requested.casefold().strip()
    returned = returned.casefold().strip()
    if not requested or requested in {"any", "anywhere"}:
        return True
    if requested in {"us", "usa", "u.s.", "united states", "america"}:
        return any(label in returned for label in ("united states", "usa", "u.s.", "america"))
    return requested in returned


def _configured_boards(variable: str) -> list[str]:
    """Read a comma-separated or JSON-array list of ATS board identifiers."""
    raw = os.getenv(variable, "").strip()
    if not raw:
        return []
    try:
        values = json.loads(raw) if raw.startswith("[") else raw.split(",")
    except json.JSONDecodeError:
        values = raw.split(",")
    return [str(value).strip() for value in values if str(value).strip()]


def _query_matches(query: str, title: str, description: str = "") -> bool:
    terms = query.casefold().split()
    text = f"{title} {description}".casefold()
    return not terms or all(term in text for term in terms)


async def fetch_jsearch(query: str, location: str, lookback_days: int = 30) -> list[dict[str, Any]]:
    """Fetch JSearch through RapidAPI when JSEARCH_API_KEY is configured."""
    load_dotenv()
    key = os.getenv("JSEARCH_API_KEY", "").strip()
    if not key:
        return []
    date_posted = "month" if lookback_days > 7 else "week"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            "https://jsearch.p.rapidapi.com/search",
            headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"},
            params={"query": f"{query} in {location}", "page": 1, "num_pages": 1,
                    "date_posted": date_posted},
        )
        response.raise_for_status()
        items = response.json().get("data", [])
    return [{
        "title": item.get("job_title"), "company": item.get("employer_name"),
        "location": item.get("job_city") or item.get("job_state") or item.get("job_country"),
        "url": item.get("job_apply_link") or item.get("job_direct_apply_link"),
        "description": item.get("job_description"),
        "posted_at": item.get("job_posted_at_datetime_utc") or item.get("job_posted_at"),
        "salary_min": item.get("job_min_salary"), "salary_max": item.get("job_max_salary"),
        "salary_currency": item.get("job_salary_currency"),
        "salary_period": item.get("job_salary_period"), "source": "jsearch",
    } for item in items if isinstance(item, dict) and _query_matches(
        query, str(item.get("job_title") or ""), str(item.get("job_description") or "")
    )]


async def _fetch_greenhouse_board(board: str, query: str, location: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
            params={"content": "true"},
        )
        response.raise_for_status()
        jobs = response.json().get("jobs", [])
    return [{
        "title": item.get("title"), "company": board,
        "location": (item.get("location") or {}).get("name"),
        "url": item.get("absolute_url"), "description": item.get("content"),
        "posted_at": item.get("updated_at"), "source": "greenhouse",
    } for item in jobs if isinstance(item, dict) and _query_matches(
        query, str(item.get("title") or ""), str(item.get("content") or "")
    )]


async def fetch_greenhouse(query: str, location: str) -> list[dict[str, Any]]:
    boards = _configured_boards("GREENHOUSE_BOARDS")
    results = await asyncio.gather(
        *[_fetch_greenhouse_board(board, query, location) for board in boards],
        return_exceptions=True,
    )
    return [item for result in results if isinstance(result, list) for item in result]


async def _fetch_lever_board(board: str, query: str, location: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"})
        response.raise_for_status()
        jobs = response.json()
    return [{
        "title": item.get("text"), "company": board,
        "location": (item.get("categories") or {}).get("location"),
        "url": item.get("hostedUrl") or item.get("applyUrl"),
        "description": item.get("descriptionPlain") or item.get("description"),
        "posted_at": item.get("createdAt"), "source": "lever",
    } for item in jobs if isinstance(item, dict) and _query_matches(
        query, str(item.get("text") or ""), str(item.get("descriptionPlain") or "")
    )]


async def fetch_lever(query: str, location: str) -> list[dict[str, Any]]:
    boards = _configured_boards("LEVER_BOARDS")
    results = await asyncio.gather(
        *[_fetch_lever_board(board, query, location) for board in boards],
        return_exceptions=True,
    )
    return [item for result in results if isinstance(result, list) for item in result]


async def _fetch_ashby_board(board: str, query: str, location: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{board}"
        )
        response.raise_for_status()
        jobs = response.json().get("jobs", [])
    return [{
        "title": item.get("title"), "company": board,
        "location": item.get("location"), "url": item.get("jobUrl"),
        "description": item.get("descriptionPlain") or item.get("descriptionHtml"),
        "posted_at": item.get("publishedAt"), "source": "ashby",
    } for item in jobs if isinstance(item, dict) and _query_matches(
        query, str(item.get("title") or ""), str(item.get("descriptionPlain") or "")
    )]


async def fetch_ashby(query: str, location: str) -> list[dict[str, Any]]:
    boards = _configured_boards("ASHBY_BOARDS")
    results = await asyncio.gather(
        *[_fetch_ashby_board(board, query, location) for board in boards],
        return_exceptions=True,
    )
    return [item for result in results if isinstance(result, list) for item in result]


async def fetch_arbeitnow(query: str, location: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get("https://www.arbeitnow.com/api/job-board-api")
        response.raise_for_status()
        data = response.json().get("data", [])
    terms = query.casefold().split()
    place = location.casefold()
    selected = []
    for item in data if isinstance(data, list) else []:
        text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
        item_location = str(item.get("location", "")).casefold()
        if terms and not all(term in text for term in terms):
            continue
        if place and not _location_matches(place, item_location):
            continue
        selected.append({
            "title": item.get("title"), "company": item.get("company_name"),
            "location": item.get("location"), "url": item.get("url"),
            "description": item.get("description"), "posted_at": item.get("created_at"),
            "source": "arbeitnow",
        })
    return selected


async def fetch_remotive(query: str, location: str) -> list[dict[str, Any]]:
    """Fetch remote-only roles; call only when the approved plan says remote."""
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get("https://remotive.com/api/remote-jobs")
        response.raise_for_status()
        data = response.json().get("jobs", [])
    terms = query.casefold().split()
    place = location.casefold()
    selected = []
    for item in data if isinstance(data, list) else []:
        text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
        item_location = str(item.get("candidate_required_location", "")).casefold()
        if terms and not all(term in text for term in terms):
            continue
        if place and place not in {"remote", "anywhere", "worldwide"} and place not in item_location:
            continue
        selected.append({
            "title": item.get("title"), "company": item.get("company_name"),
            "location": item.get("candidate_required_location"), "url": item.get("url"),
            "description": item.get("description"), "posted_at": item.get("publication_date"),
            "salary_text": item.get("salary"), "source": "remotive",
        })
    return selected


async def fetch_jooble(query: str, location: str) -> list[dict[str, Any]]:
    """Fetch Jooble only when a key is configured; 403s are isolated upstream."""
    load_dotenv()
    key = os.getenv("JOOBLE_API_KEY", "").strip()
    country = os.getenv("JOOBLE_COUNTRY", "uk").strip().lower()
    if not key:
        return []
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.post(
            f"https://{country}.jooble.org/api/{key}",
            json={"keywords": query, "location": location, "page": 1, "ResultOnPage": 50},
        )
        response.raise_for_status()
        jobs = response.json().get("jobs", [])
    return [{
        "title": item.get("title"), "company": item.get("company"),
        "location": item.get("location"), "url": item.get("link"),
        "description": item.get("snippet"), "salary_text": item.get("salary"),
        "posted_at": item.get("updated"),
        "source": "jooble",
    } for item in jobs if isinstance(item, dict)]


async def fetch_usajobs(query: str, location: str) -> list[dict[str, Any]]:
    """Fetch USAJOBS only for US locations and only with an API key."""
    load_dotenv()
    key = os.getenv("USAJOBS_API_KEY", "").strip()
    user_agent = os.getenv("USAJOBS_USER_AGENT", "").strip()
    if not key or not user_agent or not _is_us_location(location):
        return []
    params = {"Keyword": query, "ResultsPerPage": 500}
    if location.casefold() not in {"us", "usa", "u.s.", "united states", "america"}:
        params["LocationName"] = location
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get(
            "https://data.usajobs.gov/api/Search",
            params=params,
            headers={"Host": "data.usajobs.gov", "User-Agent": user_agent,
                     "Authorization-Key": key},
        )
        response.raise_for_status()
        items = response.json().get("SearchResult", {}).get("SearchResultItems", [])
    postings = []
    for item in items if isinstance(items, list) else []:
        descriptor = item.get("MatchedObjectDescriptor", {})
        places = descriptor.get("PositionLocation", [])
        title = descriptor.get("PositionTitle") or ""
        # USAJOBS occasionally emits the capital-I token as ``Al``.  Preserve
        # the source record while canonicalizing this known title typo so the
        # relevance guard does not discard valid AI roles.
        title = re.sub(r"\bAl\b", "AI", title)
        pay = (descriptor.get("PositionRemuneration") or [{}])[0]
        postings.append({
            "title": title,
            "company": descriptor.get("OrganizationName"),
            "location": ", ".join(place.get("LocationName", "") for place in places if place.get("LocationName")),
            "url": descriptor.get("PositionURI"),
            "description": (descriptor.get("UserArea", {}).get("Details", {}).get("JobSummary")),
            "posted_at": descriptor.get("PublicationStartDate"),
            "salary_min": pay.get("MinimumRange"),
            "salary_max": pay.get("MaximumRange"),
            "salary_currency": pay.get("CurrencyCode") or "USD",
            "salary_period": {"pa": "year", "per year": "year", "ph": "hour", "per hour": "hour",
                              "pm": "month", "per month": "month"}.get(
                                  str(pay.get("RateIntervalCode") or pay.get("Description") or "").lower()),
            "source": "usajobs",
        })
    return postings


class PublicJobSourcesTool(BaseTool):
    name = "public_job_sources"
    description = (
        "Fetches documented public job APIs and configured ATS boards in parallel. "
        "Never scrapes websites."
    )

    async def execute(self, input_data: Any) -> list[dict[str, Any]]:
        if not isinstance(input_data, dict):
            return []
        query = str(input_data.get("query", "")).strip()
        location = str(input_data.get("location", "")).strip()
        remote = str(input_data.get("work_mode", "")).casefold() == "remote"
        tasks = [fetch_arbeitnow(query, location)]
        if remote:
            tasks.append(fetch_remotive(query, location))
        load_dotenv()
        if os.getenv("JOOBLE_API_KEY"):
            tasks.append(fetch_jooble(query, location))
        if os.getenv("USAJOBS_API_KEY") and _is_us_location(location):
            tasks.append(fetch_usajobs(query, location))
        if os.getenv("JSEARCH_API_KEY"):
            tasks.append(fetch_jsearch(query, location))
        if _configured_boards("GREENHOUSE_BOARDS"):
            tasks.append(fetch_greenhouse(query, location))
        if _configured_boards("LEVER_BOARDS"):
            tasks.append(fetch_lever(query, location))
        if _configured_boards("ASHBY_BOARDS"):
            tasks.append(fetch_ashby(query, location))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        postings: list[dict[str, Any]] = []
        for result in results:
            if isinstance(result, list):
                postings.extend(result)
        return postings
