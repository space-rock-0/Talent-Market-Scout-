"""Validated model synthesis of a deterministic evidence summary."""

from typing import Any
import json
import re

from pydantic import BaseModel, ConfigDict, Field

from src.core.scout_state import MarketBrief
from src.services.groq_model import groq_model


class BriefNarrative(BaseModel):
    """Small strict schema supported by Groq's structured-output endpoint."""

    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=20)
    outlook_reason: str = Field(min_length=10)


async def synthesize_brief(
    draft: MarketBrief, request: Any, model: Any | None = None
) -> tuple[MarketBrief, str | None]:
    """Return a structured brief, or the evidence-backed draft on model failure."""
    if model is None:
        model = groq_model()
        if model is None:
            return draft, "No Groq key configured; deterministic brief used."
    structured = model.with_structured_output(
        BriefNarrative, method="json_schema", strict=True
    )
    metrics = draft.metrics
    safe_facts = {
        "posting_count": metrics.get("posting_count"),
        "recent_posting_count": metrics.get("recent_posting_count"),
        "disclosed_salary_count": metrics.get("disclosed_salary_count"),
        "disclosed_salary_share": metrics.get("disclosed_salary_share"),
        "median_salary": metrics.get("median_salary"),
        "middle_50_salary": metrics.get("middle_50_salary"),
        "salary_currency": metrics.get("salary_currency"),
        "top_skills": metrics.get("top_skills"),
    }
    prompt = (
        "Write a 2-3 sentence market summary and a one-line hiring-outlook reason. "
        "Do not invent salaries, candidate supply, or hiring speed. "
        "Use the exact verified counts and pay figures supplied below. "
        "The hiring outlook must note that postings measure demand, not candidate supply. "
        f"Role: {json.dumps(request.role)}. Location: {json.dumps(request.location)}. "
        f"Verified metrics: {json.dumps(safe_facts)}"
    )
    last_error = "unknown error"
    for _ in range(2):
        try:
            result = await structured.ainvoke(prompt)
            narrative = BriefNarrative.model_validate(result)
            count = int(metrics.get("posting_count") or 0)
            if not re.search(rf"\b{count}\b", narrative.summary):
                raise ValueError("Summary omitted the verified posting count")
            skills = metrics.get("top_skills") or []
            if skills and skills[0][1] < 5 and any(
                str(name).casefold() in narrative.summary.casefold() for name, _ in skills[:5]
            ):
                raise ValueError("Summary emphasized a skill found in too few postings")
            reason = narrative.outlook_reason
            if "supply" not in reason.casefold():
                reason = draft.hiring_outlook.reason
            brief = draft.model_copy(deep=True)
            brief.summary = narrative.summary
            brief.hiring_outlook.reason = reason
            return MarketBrief.model_validate(brief), None
        except Exception as exc:
            last_error = type(exc).__name__
            continue
    return draft, f"LLM structured output failed twice ({last_error}); deterministic brief used."
