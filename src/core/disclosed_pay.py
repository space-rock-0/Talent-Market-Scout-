"""Read explicit pay ranges and keep the exact wording for attribution."""

import re

_CURRENCY = r"GBP|USD|EUR|CAD|AUD|INR|£|€"
_AMOUNT = r"\d[\d,]*(?:\.\d+)?[kK]?"
_RANGE = re.compile(
    rf"(?<!\w)(?P<currency>{_CURRENCY})\s*(?P<low>{_AMOUNT})\s*(?:-|–|—|to)\s*"
    rf"(?:(?P<second>{_CURRENCY})\s*)?(?P<high>{_AMOUNT})\s*"
    r"(?:/|per\s+|a\s+)?(?P<period>hour(?:ly)?|month(?:ly)?|year(?:ly)?|annum|annual(?:ly)?)\b",
    re.I,
)


def disclosed_pay(text: str) -> dict:
    match = _RANGE.search(text)
    if not match:
        return {}
    symbols = {"£": "GBP", "€": "EUR"}
    unit = match["currency"].upper()
    currency = symbols.get(unit, unit)
    second = (match["second"] or unit).upper()
    if symbols.get(second, second) != currency:
        return {}
    def amount(value: str) -> float:
        return float(value.lower().rstrip("k").replace(",", "")) * (1000 if value.lower().endswith("k") else 1)
    low, high = amount(match["low"]), amount(match["high"])
    if not 0 < low <= high:
        return {}
    period = match["period"].lower()
    return {"salary_min": low, "salary_max": high, "salary_currency": currency,
            "salary_period": "hour" if period.startswith("hour") else "month" if period.startswith("month") else "year",
            "salary_quote": match[0]}
