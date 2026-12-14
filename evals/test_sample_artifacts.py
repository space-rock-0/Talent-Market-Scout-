"""Submission artifacts must be evidence backed and internally consistent."""

import json
from pathlib import Path

from src.core.scout_state import MarketBrief
from src.core.analytics import calculate_market_metrics


def test_two_live_samples_have_sources_and_matching_notes():
    root = Path("samples")
    for case in ("clear", "ambiguous"):
        folder = root / case
        brief = MarketBrief.model_validate_json((folder / "brief.json").read_text(encoding="utf-8"))
        markdown = (folder / "brief.md").read_text(encoding="utf-8")
        transcript = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))
        assert brief.metrics["posting_count"] == len(brief.sources)
        assert brief.run_notes.postings_analysed == len(brief.sources)
        assert len(brief.sources) > 0
        assert all(source.url and source.url.startswith("https://") for source in brief.sources)
        assert markdown == brief.markdown
        assert transcript["questions"] == brief.run_notes.questions_asked
        assert transcript["answers"] == brief.run_notes.answers_given
        computed = calculate_market_metrics(
            [source.model_dump(mode="json") for source in brief.sources],
            brief.metrics["salary_currency"],
            recent_days=transcript["plan"]["lookback_days"],
        )
        for field in ("posting_count", "recent_posting_count", "top_employer_counts",
                      "disclosed_salary_count", "median_salary", "middle_50_salary"):
            assert brief.metrics[field] == computed[field], (case, field)
        assert transcript["search_attempts"] <= 3
        assert len(brief.summary.split(". ")) in (2, 3)
    assert not json.loads((root / "clear" / "transcript.json").read_text(encoding="utf-8"))["questions"]
    assert len(json.loads((root / "ambiguous" / "transcript.json").read_text(encoding="utf-8"))["questions"]) == 2
    assert json.loads((root / "clear" / "transcript.json").read_text(encoding="utf-8"))["request"]["location"] == "Bangalore"
