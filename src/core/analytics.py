"""Deterministic market calculations used by the scout brief."""

from collections import Counter
from datetime import date, datetime
import re
from math import isfinite
from statistics import median
from typing import Any

SKILL_ALIASES = {
    "power bi": "Power BI",
    "powerbi": "Power BI",
    "tableau": "Tableau",
    "excel": "Excel",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "spark": "Spark",
    "apache spark": "Spark",
    "snowflake": "Snowflake",
    "dbt": "dbt",
    "looker": "Looker",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "data visualization": "Data visualization",
    "statistics": "Statistics",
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
        if currency and str(item.get("salary_currency") or "").upper() != currency:
            continue
        if not currency:
            continue
        low, high = item.get("salary_min"), item.get("salary_max")
        if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
            continue
        if not isfinite(low) or not isfinite(high) or low <= 0 or high < low:
            continue
        multiplier = {"hour": 2080, "month": 12, "year": 1}.get(
            item.get("salary_period", "year")
        )
        if multiplier:
            values.append(((float(low) + float(high)) / 2) * multiplier)
    return values


def _extract_skills(postings: list[dict[str, Any]]) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    names = {name.casefold(): name for name in SKILL_ALIASES.values()}
    for item in postings:
        text = f"{item.get('title', '')} {item.get('description', '')}".casefold()
        found = {
            canonical
            for alias, canonical in SKILL_ALIASES.items()
            if re.search(rf"\b{re.escape(alias)}\b", text)
        }
        for skill in item.get("llm_skills", []):
            skill = str(skill).strip()
            if skill and re.search(rf"(?<!\w){re.escape(skill.casefold())}(?!\w)", text):
                canonical = SKILL_ALIASES.get(skill.casefold(), skill)
                found.add(names.setdefault(canonical.casefold(), canonical))
        counts.update(found)
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10]


def _percentile(values: list[float], fraction: float) -> float:
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def calculate_market_metrics(
    postings: list[dict[str, Any]], currency: str | None = None,
    recent_days: int = 30,
) -> dict[str, Any]:
    if currency is None:
        currencies = Counter(
            str(item["salary_currency"]).upper()
            for item in postings
            if item.get("salary_currency") and _salary_values([item], str(item["salary_currency"]).upper())
        )
        currency = currencies.most_common(1)[0][0] if currencies else None
    salaries = _salary_values(postings, currency)
    employers = Counter()
    employer_names = {}
    for item in postings:
        name = " ".join(str(item.get("company") or "").split())
        if name:
            employers[employer_names.setdefault(name.casefold(), name)] += 1
    recent_cutoff = date.today().toordinal() - recent_days
    recent = 0
    dated = 0
    for item in postings:
        posted = item.get("posted_at")
        if isinstance(posted, str):
            try:
                posted = date.fromisoformat(posted[:10])
            except ValueError:
                posted = None
        if isinstance(posted, datetime):
            posted = posted.date()
        if isinstance(posted, date) and posted <= date.today():
            dated += 1
            recent += int(posted.toordinal() >= recent_cutoff)
    ordered = sorted(salaries)
    middle = None
    if ordered:
        q1 = _percentile(ordered, 0.25)
        q3 = _percentile(ordered, 0.75)
        middle = [q1, q3]
    disclosed_count = len(salaries)
    advertised = sum(
        not item.get("salary_is_predicted") and any(
            isinstance(value, (int, float)) and isfinite(value) and value > 0
            for value in (item.get("salary_min"), item.get("salary_max"))
        ) for item in postings
    )
    return {
        "posting_count": len(postings),
        "salary_currency": currency,
        "salary_period": "year",
        "dated_posting_count": dated,
        "named_employer_posting_count": sum(employers.values()),
        "employer_count": len(employers),
        "top_employer_counts": dict(employers.most_common(5)),
        "recent_posting_count": recent,
        "disclosed_salary_count": disclosed_count,
        "advertised_pay_count": advertised,
        "advertised_pay_share": advertised / len(postings) if postings else 0.0,
        "disclosed_salary_share": round(disclosed_count / len(postings), 4)
        if postings
        else 0.0,
        "median_salary": median(salaries) if salaries else None,
        "middle_50_salary": middle,
        "top_employers": [name for name, _ in employers.most_common(5)],
        "top_skills": _extract_skills(postings),
    }
