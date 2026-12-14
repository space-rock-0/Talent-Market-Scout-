from src.core.analytics import calculate_market_metrics
from datetime import date


def test_market_metrics_exclude_predicted_salary():
    postings = [
        {"company": "Acme", "salary_min": 80_000, "salary_max": 100_000, "salary_currency": "USD"},
        {
            "company": "Beta",
            "salary_min": 200_000,
            "salary_max": 220_000,
            "salary_is_predicted": True,
        },
        {"company": "Acme"},
    ]
    result = calculate_market_metrics(postings)
    assert result["posting_count"] == 3
    assert result["disclosed_salary_count"] == 1
    assert result["disclosed_salary_share"] == 0.3333
    assert result["median_salary"] == 90_000
    assert result["top_employers"] == ["Acme", "Beta"]


def test_salary_metrics_do_not_mix_currencies_or_invalid_ranges():
    postings = [
        {"salary_min": 20, "salary_max": 30, "salary_period": "hour", "salary_currency": "EUR"},
        {"salary_min": 50_000, "salary_max": 70_000, "salary_period": "year", "salary_currency": "EUR"},
        {"salary_min": 300_000, "salary_max": 400_000, "salary_period": "year", "salary_currency": "USD"},
        {"salary_min": 100_000, "salary_max": 20_000, "salary_period": "year", "salary_currency": "EUR"},
    ]
    result = calculate_market_metrics(postings, "EUR")
    assert result["disclosed_salary_count"] == 2
    assert result["median_salary"] == 56_000
    assert result["middle_50_salary"] == [54_000, 58_000]


def test_currency_is_inferred_when_request_omits_it():
    postings = [
        {"salary_min": 60_000, "salary_max": 80_000, "salary_currency": "GBP"},
        {"salary_min": 70_000, "salary_max": 90_000, "salary_currency": "GBP"},
        {"salary_min": 100_000, "salary_max": 120_000, "salary_currency": "EUR"},
    ]
    result = calculate_market_metrics(postings)
    assert result["salary_currency"] == "GBP"
    assert result["disclosed_salary_count"] == 2
    assert result["median_salary"] == 75_000


def test_recent_iso_dates_survive_parallel_batch_serialization():
    result = calculate_market_metrics([{"posted_at": date.today().isoformat()}])
    assert result["recent_posting_count"] == 1


def test_skills_are_counted_once_per_posting_and_aliases_are_normalized():
    result = calculate_market_metrics([
        {"title": "Analyst", "description": "Postgres PostgreSQL PowerBI"},
        {"title": "Analyst", "description": "PostgreSQL Power BI"},
    ])
    assert ("PostgreSQL", 2) in result["top_skills"]
    assert ("Power BI", 2) in result["top_skills"]
def test_salary_review_accepts_source_fragments_and_rejects_invented_amount(monkeypatch):
    import asyncio
    from src.services import salary_extraction

    class Model:
        def with_structured_output(self, *args, **kwargs):
            return self

    async def review(*args):
        return {"ranges": [dict(index=i, currency="GBP", lower="70000", upper=high, period="annual")
                           for i, high in enumerate(["90000", "99999"])]}

    monkeypatch.setattr(salary_extraction, "groq_model", Model)
    monkeypatch.setattr(salary_extraction, "invoke_with_callbacks", review)
    rows = [{"salary_text": "GBP annual base salary between 70000 and 90000"} for _ in range(2)]
    asyncio.run(salary_extraction.recover_salary_fields(rows))
    assert rows[0]["salary_max"] == 90000
    assert rows[0]["salary_quote"] == rows[0]["salary_text"]
    assert "salary_max" not in rows[1]
