"""LangGraph workflow for the complete talent-market scout."""

import re
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from src.core.analytics import calculate_market_metrics
from src.core.checkpoint_serde import scout_serializer
from src.core.formatter import render_markdown
from src.core.scout_state import (
    HiringOutlook,
    HiringRequest,
    EvidenceRef,
    MarketBrief,
    MarketInsight,
    JobPosting,
    Recommendations,
    RunNotes,
    ScoutIntake,
    ScoutState,
    SearchPlan,
)
from src.tools.job_postings import normalize_postings
from src.services.tool_calling import search_postings_with_model
from src.services.brief_synthesis import synthesize_brief
from src.services.posting_analysis import assess_posting_batch
from observability.scout_events import record_event


def intake_request(state: ScoutState) -> ScoutState:
    request = HiringRequest.model_validate(state["request"])
    return {"request": request, "intake_complete": True}


def assess_request(state: ScoutState) -> ScoutState:
    request = state["request"]
    questions = []
    if request.role.casefold() in {"engineer", "analyst", "developer", "any"}:
        questions.append(f"Which specialty should we search for within '{request.role}'?")
    if request.location.casefold() in {
        "any",
        "anywhere",
        "unspecified",
        "texas",
        "california",
        "florida",
        "new york",
    }:
        questions.append("Which location or remote hiring region should we search?")
    return {"questions": questions[:3]}


def route_request(state: ScoutState) -> Literal["clarify", "plan"]:
    return "clarify" if state.get("questions") else "plan"


def _answer_list(value: Any) -> list[str]:
    if isinstance(value, dict):
        value = value.get("answers", [])
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def clarify(state: ScoutState) -> ScoutState:
    answers = _answer_list(interrupt({"questions": state["questions"]}))
    request = state["request"]
    for question, answer in zip(state["questions"], answers):
        if answer.casefold() in {"any", "not sure", "no preference"}:
            continue
        if "specialty" in question.casefold():
            request = request.model_copy(update={"role": f"{answer} {request.role}"})
        elif "location" in question.casefold():
            request = request.model_copy(update={"location": answer})
    return {"request": request, "clarification_answers": answers}


def plan_search(state: ScoutState) -> ScoutState:
    request = state["request"]
    titles = [request.role]
    if request.seniority:
        titles.append(f"{request.seniority} {request.role}")
    if request.work_mode:
        titles.append(f"{request.role} {request.work_mode}")
    if len(titles) == 1 and " " in request.role:
        titles.append(request.role.replace(" ", "-"))
    plan = SearchPlan(
        request=request,
        titles=list(dict.fromkeys(titles)),
        location=request.location,
        lookback_days=30,
        target_postings=15,
    )
    return {"plan": plan, "search_attempt": 0}


def approve_search_plan(state: ScoutState) -> ScoutState:
    decision = interrupt({"search_plan": state["plan"].model_dump(mode="json")})
    if not isinstance(decision, dict) or decision.get("approve") is not True:
        return {"plan_approved": False}
    updates = decision.get("plan_updates", {})
    allowed = {key: value for key, value in updates.items()
               if key in {"titles", "location", "lookback_days", "target_postings"}}
    plan_data = state["plan"].model_dump()
    plan_data.update(allowed)
    request = state["request"]
    if "location" in allowed:
        request = request.model_copy(update={"location": allowed["location"]})
        plan_data["request"] = request.model_dump()
    return {"plan": SearchPlan.model_validate(plan_data), "request": request,
            "plan_approved": True}


def route_plan_approval(state: ScoutState) -> Literal["approve", "fetch"]:
    return "approve" if state.get("approve_plan") else "fetch"


def route_approved(state: ScoutState) -> Literal["fetch", "end"]:
    return "fetch" if state.get("plan_approved") else "end"


async def fetch_postings(state: ScoutState) -> ScoutState:
    raw = state.get("candidate_postings", [])
    try:
        if not raw and state.get("live_source"):
            raw = await search_postings_with_model(
                state["plan"].titles[min(state.get("search_attempt", 0), len(state["plan"].titles) - 1)],
                state["plan"].location,
                state["plan"].lookback_days,
            )
        postings = []
        for item in normalize_postings(raw):
            try:
                posting = JobPosting.model_validate(item)
                role_terms = set(re.findall(r"[a-z0-9]+", state["request"].role.casefold()))
                title_terms = set(re.findall(r"[a-z0-9]+", posting.title.casefold()))
                if not role_terms.issubset(title_terms):
                    continue
                if state.get("live_source") and posting.location:
                    requested = state["plan"].location.casefold()
                    if requested not in posting.location.casefold() and requested not in {
                        "united kingdom", "uk", "england", "united states", "usa", "india",
                        "germany", "canada", "australia",
                    }:
                        continue
                mode = state["request"].work_mode
                if mode:
                    details = f"{posting.title} {posting.description or ''}".casefold()
                    indicators = {"remote": ("remote",), "hybrid": ("hybrid",),
                                  "on-site": ("on-site", "onsite", "in office", "in-office")}
                    if not any(word in details for word in indicators[mode]):
                        continue
                postings.append(posting)
            except ValueError:
                continue
        previous = state.get("postings", []) if state.get("live_source") else []
        combined = normalize_postings(
            [item.model_dump(mode="json") for item in previous]
            + [item.model_dump(mode="json") for item in postings]
        )
        record_event("posting_fetch", attempt=state.get("search_attempt", 0) + 1,
                     postings=len(combined), status="ok")
        return {"postings": [JobPosting.model_validate(item) for item in combined], "fetch_error": None}
    except Exception as exc:
        if isinstance(exc, RuntimeError) and str(exc).startswith(
            ("Adzuna returned HTTP ", "Adzuna request failed:", "Jobs API request failed:")
        ):
            category = str(exc)
        else:
            category = type(exc).__name__
        record_event("posting_fetch", attempt=state.get("search_attempt", 0) + 1,
                     postings=len(state.get("postings", [])), status="error",
                     reason=category)
        return {"postings": state.get("postings", []),
                "fetch_error": f"Posting source unavailable: {category}"}


def route_after_fetch(state: ScoutState) -> Literal["broaden", "analyze"]:
    plan = state["plan"]
    retry_limit = 2
    if state.get("live_source"):
        retry_limit = min(2, state.get("live_max_searches", 1) - 1)
    if len(state.get("postings", [])) < plan.target_postings and state.get("search_attempt", 0) < retry_limit:
        return "broaden"
    return "analyze"


def broaden_search(state: ScoutState) -> ScoutState:
    plan = state["plan"]
    attempt = state.get("search_attempt", 0) + 1
    broader = plan.model_copy(
        update={"lookback_days": min(90, plan.lookback_days + 30)}
    )
    return {"plan": broader, "search_attempt": attempt}


def prepare_analysis(state: ScoutState) -> ScoutState:
    return {"analysis_results": []}


def dispatch_batches(state: ScoutState) -> list[Send]:
    postings = state.get("postings", [])
    batches = [postings[index:index + 50] for index in range(0, len(postings), 50)] or [[]]
    return [Send("analyze_batch", {
        "batch_index": index, "batch_postings": batch,
        "request": state["request"], "live_source": state.get("live_source", False),
    }) for index, batch in enumerate(batches)]


async def analyze_batch(state: dict[str, Any]) -> ScoutState:
    postings = [item.model_dump(mode="json") for item in state["batch_postings"]]
    note = None
    if state["live_source"] and postings:
        skills, note = await assess_posting_batch(
            postings, state["request"].role, state["request"].location
        )
        for index, names in skills.items():
            postings[index]["llm_skills"] = names
    record_event("analysis_batch", batch=state["batch_index"], postings=len(postings),
                 status="fallback" if note and "failed" in note else "ok")
    return {"analysis_results": [{
        "index": state["batch_index"], "postings": postings, "note": note,
    }]}


def merge_analysis(state: ScoutState) -> ScoutState:
    results = sorted(state["analysis_results"], key=lambda item: item["index"])
    raw_postings = [posting for batch in results for posting in batch["postings"]]
    metrics = calculate_market_metrics(raw_postings, state["request"].currency)
    return {"metrics": metrics, "analysis_batches": len(results)}


async def write_brief(state: ScoutState) -> ScoutState:
    metrics = state["metrics"]
    count = metrics["posting_count"]
    confidence = "High" if count >= 50 else "Medium" if count >= 15 else "Low"
    middle = metrics["middle_50_salary"]
    currency = metrics["salary_currency"]
    salary_band = (
        f"{currency or 'Unspecified currency'} {middle[0]:,.0f}–{middle[1]:,.0f} per year"
        if middle
        else "Insufficient disclosed salary data"
    )
    top_skills = [skill for skill, _ in metrics["top_skills"][:5]]
    top_skill_count = metrics["top_skills"][0][1] if metrics["top_skills"] else 0
    skill_confidence = "High" if top_skill_count >= 50 else "Medium" if top_skill_count >= 15 else "Low"
    assumptions = [
        "Confidence thresholds: High at 50+ postings, Medium at 15–49, Low below 15."
    ]
    if count < state["plan"].target_postings:
        attempts = state.get("search_attempt", 0) + 1
        assumptions.append(
            f"Fewer postings than target remained after {attempts} search attempt(s)."
        )
    if not metrics["disclosed_salary_count"]:
        assumptions.append("No reliable disclosed salary data was available.")
    if state.get("fetch_error"):
        assumptions.append(state["fetch_error"])
    for batch in state.get("analysis_results", []):
        if batch.get("note") and batch["note"] not in assumptions:
            assumptions.append(batch["note"])
    if state["request"].currency is None and currency:
        assumptions.append(f"Salary currency inferred from the most common disclosed currency: {currency}.")
    if any(answer.casefold() in {"any", "not sure", "no preference"}
           for answer in state.get("clarification_answers", [])):
        assumptions.append("A clarification answer remained broad; the original request was retained.")
    outlook = "Hard to fill" if count >= 100 else "Competitive"
    outlook_reason = (
        f"Demand proxy: {count} relevant ads were found; candidate supply was not measured."
    )
    brief = MarketBrief(
        summary=(
            "The jobs source was unavailable, so this run cannot assess the market. "
            "Retry after the source recovers."
            if state.get("fetch_error") and count == 0
            else (
                f"The search found {count} relevant postings for {state['request'].role} "
                f"in {state['request'].location}, {metrics['recent_posting_count']} posted within 30 days. "
                + (f"Median disclosed pay was {currency} {metrics['median_salary']:,.0f} per year; "
                   if metrics["median_salary"] is not None else
                   "Pay disclosure was too limited for a reliable salary band; ")
                + "candidate supply was not measured."
            )
        ),
        insights=[
            MarketInsight(
                finding=f"{metrics['recent_posting_count']} postings were posted in the last 30 days.",
                confidence=confidence,
                supporting_postings=count,
                rationale=f"Computed from {count} normalized postings.",
            ),
            MarketInsight(
                finding=f"Top hiring employers: {', '.join(metrics['top_employers']) or 'not available'}.",
                confidence=confidence,
                supporting_postings=count,
                rationale="Employer names were counted once per posting.",
            ),
            MarketInsight(
                finding=f"{metrics['disclosed_salary_share']:.0%} of postings disclose usable pay.",
                confidence=confidence,
                supporting_postings=count,
                rationale=f"{metrics['disclosed_salary_count']} of {count} ads had valid disclosed pay; predicted and missing salaries were excluded.",
            ),
            MarketInsight(
                finding=(f"Median disclosed pay: {currency} {metrics['median_salary']:,.0f} per year."
                         if metrics["median_salary"] is not None else "No reliable disclosed salary median."),
                confidence=("High" if metrics["disclosed_salary_count"] >= 50 else
                            "Medium" if metrics["disclosed_salary_count"] >= 15 else "Low"),
                supporting_postings=metrics["disclosed_salary_count"],
                rationale="Annualized midpoint of each valid salary range in one currency.",
            ),
            MarketInsight(
                finding=("Most requested skills: " + ", ".join(top_skills) + "."
                         if top_skills else "No recurring skills were identified."),
                confidence=skill_confidence,
                supporting_postings=top_skill_count,
                rationale="Each skill was counted at most once per posting; known aliases were merged.",
            ),
        ],
        recommendations=Recommendations(
            suggested_title=state["request"].role,
            salary_band=salary_band,
            top_skills=top_skills,
        ),
        hiring_outlook=HiringOutlook(
            label=outlook,
            reason=outlook_reason,
        ),
        run_notes=RunNotes(
            questions_asked=state.get("questions", []),
            answers_given=state.get("clarification_answers", []),
            postings_analysed=count,
            assumptions=assumptions,
        ),
        metrics=metrics,
        sources=[EvidenceRef.model_validate(item.model_dump()) for item in state.get("postings", [])],
    )
    if state.get("live_source"):
        brief, synthesis_note = await synthesize_brief(brief, state["request"])
        if synthesis_note:
            brief.run_notes.assumptions.append(synthesis_note)
    return {"brief": brief.model_copy(update={"markdown": render_markdown(brief)})}


def build_scout_graph(checkpointer=None, store=None):
    graph = StateGraph(ScoutState)
    graph.add_node("intake", intake_request)
    graph.add_node("assess", assess_request)
    graph.add_node("clarify", clarify)
    graph.add_node("plan", plan_search)
    graph.add_node("approve", approve_search_plan)
    graph.add_node("fetch", fetch_postings)
    graph.add_node("broaden", broaden_search)
    graph.add_node("prepare_analysis", prepare_analysis)
    graph.add_node("analyze_batch", analyze_batch)
    graph.add_node("merge_analysis", merge_analysis)
    graph.add_node("brief", write_brief)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "assess")
    graph.add_conditional_edges("assess", route_request, {"clarify": "clarify", "plan": "plan"})
    graph.add_edge("clarify", "plan")
    graph.add_conditional_edges("plan", route_plan_approval, {"approve": "approve", "fetch": "fetch"})
    graph.add_conditional_edges("approve", route_approved, {"fetch": "fetch", "end": END})
    graph.add_conditional_edges("fetch", route_after_fetch, {"broaden": "broaden", "analyze": "prepare_analysis"})
    graph.add_edge("broaden", "fetch")
    graph.add_conditional_edges("prepare_analysis", dispatch_batches, ["analyze_batch"])
    graph.add_edge("analyze_batch", "merge_analysis")
    graph.add_edge("merge_analysis", "brief")
    graph.add_edge("brief", END)
    return graph.compile(checkpointer=checkpointer or MemorySaver(serde=scout_serializer()), store=store)


def build_intake_graph():
    """Compatibility graph used by the lightweight intake endpoint."""
    graph = StateGraph(ScoutState)
    graph.add_node("intake", intake_request)
    graph.add_node("assess", assess_request)
    graph.add_node("clarify", lambda state: {"result": ScoutIntake(status="needs_clarification", questions=state["questions"])})
    graph.add_node("plan", lambda state: {"result": ScoutIntake(status="search_planned", questions=[], plan=SearchPlan(request=state["request"], titles=[state["request"].role], location=state["request"].location))})
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "assess")
    graph.add_conditional_edges("assess", route_request, {"clarify": "clarify", "plan": "plan"})
    graph.add_edge("clarify", END)
    graph.add_edge("plan", END)
    return graph.compile()
