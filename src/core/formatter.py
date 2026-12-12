"""Render validated market briefs for API and human consumption."""

from src.core.scout_state import MarketBrief


def render_markdown(brief: MarketBrief) -> str:
    insights = "\n".join(
        f"- **{item.confidence}** ({item.supporting_postings} postings): "
        f"{item.finding} — {item.rationale}"
        for item in brief.insights
    )
    skills = ", ".join(brief.recommendations.top_skills) or "No recurring skills identified"
    questions = "\n".join(
        f"- Q: {question} A: {brief.run_notes.answers_given[index] if index < len(brief.run_notes.answers_given) else 'No answer'}"
        for index, question in enumerate(brief.run_notes.questions_asked)
    ) or "- None"
    sources = "\n".join(
        f"- [{item.title}]({item.url}) — {item.company or 'Unknown employer'}, {item.location or 'Unknown location'}"
        if item.url else f"- {item.title} — {item.company or 'Unknown employer'}, {item.location or 'Unknown location'}"
        for item in brief.sources[:20]
    ) or "- No posting sources available"
    return (
        f"## Summary\n{brief.summary}\n\n"
        f"## Insights\n{insights or '- Insufficient evidence.'}\n\n"
        "## Recommendations\n"
        f"- Suggested title: {brief.recommendations.suggested_title}\n"
        f"- Salary band: {brief.recommendations.salary_band}\n"
        f"- Top skills: {skills}\n\n"
        "## Hiring outlook\n"
        f"**{brief.hiring_outlook.label}** — {brief.hiring_outlook.reason}\n\n"
        "## Run notes\n"
        f"- Postings analysed: {brief.run_notes.postings_analysed}\n"
        f"- Clarification:\n{questions}\n"
        f"- Assumptions: {', '.join(brief.run_notes.assumptions) or 'None'}\n\n"
        f"## Posting sources\n{sources}\n"
        + (f"\n{len(brief.sources) - 20} more source records are in the JSON brief.\n" if len(brief.sources) > 20 else "")
    )
