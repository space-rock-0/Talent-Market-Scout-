import asyncio

from src.core.scout_state import HiringRequest, SearchPlan
from src.services.search_planning import draft_search_plan


class FakeStructured:
    async def ainvoke(self, _prompt, **_kwargs):
        return {
            "titles": ["Platform Engineer", "Infrastructure Engineer"],
            "locations": ["Amsterdam", "Netherlands"],
            "lookback_days": 45,
            "target_postings": 25,
            "rationale": "Use adjacent infrastructure titles in the requested market.",
        }


class FakeModel:
    def with_structured_output(self, _schema, **_kwargs):
        return FakeStructured()


def test_llm_drafts_and_constrains_search_plan():
    request = HiringRequest(role="Platform Engineer", location="Amsterdam")
    fallback = SearchPlan(
        request=request,
        titles=["Platform Engineer"],
        location="Amsterdam",
        locations=["Amsterdam"],
    )

    plan, source = asyncio.run(draft_search_plan(request, fallback, model=FakeModel()))

    assert source == "llm"
    assert plan.titles == ["Platform Engineer", "Infrastructure Engineer"]
    assert plan.locations == ["Amsterdam", "Netherlands"]
    assert plan.lookback_days == 45
    assert plan.target_postings == 25


def test_llm_plan_failure_uses_deterministic_fallback():
    class FailingModel:
        def with_structured_output(self, _schema, **_kwargs):
            raise RuntimeError("planner unavailable")

    request = HiringRequest(role="Data Analyst", location="Berlin")
    fallback = SearchPlan(
        request=request,
        titles=["Data Analyst"],
        location="Berlin",
        locations=["Berlin"],
    )

    plan, source = asyncio.run(draft_search_plan(request, fallback, model=FailingModel()))

    assert source == "deterministic_fallback"
    assert plan == fallback


def test_llm_target_is_bounded_to_realistic_live_sample():
    class LargeModel:
        def with_structured_output(self, _schema, **_kwargs):
            class Structured:
                async def ainvoke(self, _prompt, **_kwargs):
                    return {"titles": ["Data Analyst"], "locations": ["Bangalore"],
                            "lookback_days": 30, "target_postings": 200,
                            "rationale": "Broad market search"}
            return Structured()

    request = HiringRequest(role="Data Analyst", location="Bangalore")
    fallback = SearchPlan(request=request, titles=["Data Analyst"], location="Bangalore")
    plan, source = asyncio.run(draft_search_plan(request, fallback, model=LargeModel()))
    assert source == "llm"
    assert plan.target_postings == 50
