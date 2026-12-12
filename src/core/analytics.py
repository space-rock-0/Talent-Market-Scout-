"""Deterministic market calculations used by the scout brief."""

from collections import Counter
from datetime import date, datetime
import re
from statistics import median
from typing import Any

SKILL_ALIASES = {
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "python": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "sql": "SQL",
}


def _salary_values(postings: list[dict[str, Any]], currency: str | None) -> list[float]:
    values = []
    for item in postings:
        if item.get("salary_is_predicted"):
            continue
        if currency and item.get("salary_currency") != currency:
            continue
        if not currency and item.get("salary_currency"):
            continue
        low, high = item.get("salary_min"), item.get("salary_max")
        if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
            continue
        if low < 0 or high < low:
            continue
        multiplier = {"hour": 2080, "month": 12, "year": 1}.get(
            item.get("salary_period", "year")
        )
        if multiplier:
            values.append(((float(low) + float(high)) / 2) * multiplier)
    return values


def _extract_skills(postings: list[dict[str, Any]]) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for item in postings:
        text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
        found = {
            canonical
            for alias, canonical in SKILL_ALIASES.items()
            if re.search(rf"\b{re.escape(alias)}\b", text)
        }
        for skill in item.get("llm_skills", []):
            canonical = SKILL_ALIASES.get(skill.casefold(), skill)
            if canonical.casefold() in text:
                found.add(canonical)
        counts.update(found)
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10]


def _percentile(values: list[float], fraction: float) -> float:
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def calculate_market_metrics(
    postings: list[dict[str, Any]], currency: str | None = None
) -> dict[str, Any]:
    if currency is None:
        currencies = Counter(
            str(item["salary_currency"]).upper()
            for item in postings
            if item.get("salary_currency") and not item.get("salary_is_predicted")
        )
        currency = currencies.most_common(1)[0][0] if currencies else None
    salaries = _salary_values(postings, currency)
    employers = Counter(
        str(item["company"]).strip()
        for item in postings
        if item.get("company")
    )
    recent_cutoff = date.today().toordinal() - 30
    recent = 0
    for item in postings:
        posted = item.get("posted_at")
        if isinstance(posted, str):
            try:
                posted = date.fromisoformat(posted[:10])
            except ValueError:
                posted = None
        if isinstance(posted, datetime):
            posted = posted.date()
        if isinstance(posted, date) and posted.toordinal() >= recent_cutoff:
            recent += 1
    ordered = sorted(salaries)
    middle = None
    if ordered:
        q1 = _percentile(ordered, 0.25)
        q3 = _percentile(ordered, 0.75)
        middle = [q1, q3]
    disclosed_count = len(salaries)
    return {
        "posting_count": len(postings),
        "salary_currency": currency,
        "recent_posting_count": recent,
        "disclosed_salary_count": disclosed_count,
        "disclosed_salary_share": round(disclosed_count / len(postings), 4)
        if postings
        else 0.0,
        "median_salary": median(salaries) if salaries else None,
        "middle_50_salary": middle,
        "top_employers": [name for name, _ in employers.most_common(5)],
        "top_skills": _extract_skills(postings),
    }
