"""LLM-drafted search plans with strict, bounded validation."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.core.scout_state import HiringRequest, SearchPlan
from src.services.groq_model import groq_model
from observability.instrumentation import invoke_with_callbacks


class LLMSearchPlan(BaseModel):
    """The part of a search plan the model is allowed to decide."""

    model_config = ConfigDict(extra="forbid")

    titles: list[str] = Field(min_length=1, max_length=8)
    locations: list[str] = Field(min_length=1, max_length=8)
    lookback_days: int = Field(ge=1, le=90)
    target_postings: int = Field(ge=1, le=500)
    rationale: str = Field(min_length=1, max_length=500)


async def draft_search_plan(
    request: HiringRequest,
    fallback: SearchPlan,
    model: Any | None = None,
) -> tuple[SearchPlan, str]:
    """Ask the LLM to draft a plan, falling back safely when unavailable.

    The model decides search variants, market expansion, date window, and sample
    size. The request constraints and schema bounds remain authoritative.
    """
    if model is None:
        model = groq_model()
    if model is None:
        return fallback, "deterministic"

    prompt = (
        "Draft a simple, practical job-posting search plan for this hiring request. "
        "Choose relevant title variants, location variants, a lookback window, and a "
        "target number of postings between 15 and 50 for a realistic live sample. Keep variants concise and relevant; broaden the "
        "market only when useful. Do not invent employers or job postings. "
        "The plan will be used to call a real job-postings tool. "
        f"Hiring request: {request.model_dump_json()}"
    )
    try:
        structured = model.with_structured_output(
            LLMSearchPlan, method="json_schema", strict=True
        )
        result = LLMSearchPlan.model_validate(
            await invoke_with_callbacks(structured, prompt)
        )
        locations = list(dict.fromkeys(
            [value.strip() for value in result.locations if value.strip()]
        ))
        titles = list(dict.fromkeys(
            [value.strip() for value in result.titles if value.strip()]
        ))
        if not titles or not locations:
            raise ValueError("The LLM returned an empty search dimension")
        # Keep the primary user request represented in the actual search plan.
        if request.role.casefold() not in {title.casefold() for title in titles}:
            titles.insert(0, request.role)
        if request.location.casefold() not in {location.casefold() for location in locations}:
            locations.insert(0, request.location)
        plan = SearchPlan(
            request=request,
            titles=titles[:8],
            location=locations[0],
            locations=locations[:8],
            lookback_days=result.lookback_days,
            target_postings=min(result.target_postings, 50),
        )
        return plan, "llm"
    except Exception:
        return fallback, "deterministic_fallback"
