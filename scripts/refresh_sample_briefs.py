"""Re-render saved live evidence after deterministic brief-rule changes."""

from pathlib import Path

from src.core.formatter import render_markdown
from src.core.scout_state import MarketBrief
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


def refresh() -> None:
    for case in ("clear", "ambiguous"):
        folder = Path("samples") / case
        path = folder / "brief.json"
        brief = MarketBrief.model_validate_json(path.read_text(encoding="utf-8"))
        for source in brief.sources:
            if source.url:
                parsed = urlparse(source.url)
                safe_query = urlencode([
                    (key, value) for key, value in parse_qsl(parsed.query)
                    if key.casefold() not in {"utm_source", "app_id", "app_key", "api_key", "token"}
                ])
                source.url = urlunparse(parsed._replace(query=safe_query))
        count = brief.metrics["posting_count"]
        recent = brief.metrics["recent_posting_count"]
        title = brief.recommendations.suggested_title
        location = "London" if case == "clear" else "Austin"
        brief.summary = (
            f"The search found {count} relevant {title} postings in {location}, "
            f"{recent} posted within 30 days. Pay disclosure was too limited "
            "for a reliable salary band; candidate supply was not measured."
        )
        brief.hiring_outlook.label = "Competitive"
        brief.hiring_outlook.reason = (
            f"Demand proxy: {count} relevant ads were found; candidate supply was not measured."
        )
        top_skill_count = brief.metrics["top_skills"][0][1] if brief.metrics["top_skills"] else 0
        skill_insight = brief.insights[-1]
        skill_insight.supporting_postings = top_skill_count
        skill_insight.confidence = (
            "High" if top_skill_count >= 50 else "Medium" if top_skill_count >= 15 else "Low"
        )
        brief.markdown = render_markdown(brief)
        path.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
        (folder / "brief.md").write_text(brief.markdown, encoding="utf-8")
        print(f"Refreshed {case} from {count} saved source records")


if __name__ == "__main__":
    refresh()
