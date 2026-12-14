"""LangGraph workflow for the complete talent-market scout."""

import re
import asyncio
from datetime import date
from typing import Any, Literal
from collections import Counter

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
from src.tools.adzuna_quota import adzuna_quota_status
from src.services.tool_calling import search_postings_with_model
from src.services.brief_synthesis import synthesize_brief
from src.services.salary_extraction import recover_salary_fields
from src.services.posting_analysis import assess_posting_batch
from src.services.search_planning import draft_search_plan
from observability.scout_events import record_event
from observability.instrumentation import current_metrics, observation, score


# Conservative expansions used only on bounded retry attempts.
ROLE_EXPANSIONS = {
    "ai": ["artificial intelligence", "machine learning", "ai engineer"],
    "ml": ["machine learning", "artificial intelligence"],
    "software engineer": ["software developer"],
    "software developer": ["software engineer"],
    "data analyst": ["business analyst"],
    "product designer": ["ux designer"],
    "ux designer": ["product designer"],
}

LOCATION_EXPANSIONS = {
    "austin": ["Austin, Texas", "Texas"],
    "berlin": ["Berlin metropolitan area", "Germany"],
    "london": ["Greater London", "United Kingdom"],
    "toronto": ["Greater Toronto Area", "Canada"],
    "bangalore": ["Bengaluru", "India"],
    "bengaluru": ["Bangalore", "India"],
}
MAX_ANALYSIS_POSTINGS = 1000
ANALYSIS_BATCH_SIZE = 50


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))


def _planned_titles(request: HiringRequest) -> list[str]:
    role = request.role.strip()
    role_key = role.casefold()
    expansions = list(ROLE_EXPANSIONS.get(role_key, []))
    role_terms = set(re.findall(r"[a-z0-9]+", role_key))
    # A compound AI role needs distinct API queries.  Searching only the
    # literal phrase misses postings indexed under the common synonyms.
    if "ai" in role_terms and "engineer" in role_terms:
        expansions.extend([
            "artificial intelligence engineer",
            "machine learning engineer",
            "ai software engineer",
        ])
    return _unique([role, *expansions])[:8]


def _planned_locations(location: str) -> list[str]:
    return _unique([
        location,
        *LOCATION_EXPANSIONS.get(location.casefold(), []),
    ])[:8]


def intake_request(state: ScoutState) -> ScoutState:
    request = HiringRequest.model_validate(state["request"])
    return {"request": request, "intake_complete": True}


def assess_request(state: ScoutState) -> ScoutState:
    request = state["request"]
    questions = []
    if request.role.casefold() in {"engineer", "analyst", "developer", "any", "ai", "ml", "data"}:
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
    return [str(item).strip() if item is not None else "" for item in value]


def _needs_clarification_answer(question: str, answer: str, request: HiringRequest) -> bool:
    value = answer.casefold().strip()
    if not value or value in {"any", "not sure", "unsure", "unknown", "i don't know", "idk", "maybe", "same"}:
        return True
    if "specialty" in question.casefold():
        return value in {request.role.casefold(), "engineer", "analyst", "developer", "ai", "ml", "data"}
    return value in {request.location.casefold(), "anywhere", "unspecified", "remote"}


def clarify(state: ScoutState) -> ScoutState:
    request = state["request"]
    questions = state["questions"]
    answers: list[str | None] = [None] * len(questions)
    pending = list(range(len(questions)))
    note = None
    while pending:
        payload: dict[str, Any] = {"questions": [questions[index] for index in pending]}
        if note:
            payload["note"] = note
        provided = _answer_list(interrupt(payload))
        for index, answer in zip(pending, provided):
            if answer.casefold() == "no preference" or not _needs_clarification_answer(
                questions[index], answer, request
            ):
                answers[index] = answer
        pending = [index for index, answer in enumerate(answers) if answer is None]
        note = "Please give a specific answer, or say 'no preference' explicitly."
    for question, answer in zip(questions, answers):
        if answer.casefold() == "no preference":
            continue
        if "specialty" in question.casefold():
            current_role = request.role.casefold()
            answer_role = answer.casefold()
            complete_title = any(word in answer_role.split() for word in
                                 ("engineer", "developer", "analyst", "scientist", "designer", "manager"))
            role = answer if current_role in answer_role or complete_title else f"{answer} {request.role}"
            request = request.model_copy(update={"role": role})
        elif "location" in question.casefold():
            request = request.model_copy(update={"location": answer})
    return {"request": request, "clarification_answers": answers}


def plan_search(state: ScoutState) -> ScoutState:
    request = state["request"]
    titles = _planned_titles(request)
    plan = SearchPlan(
        request=request,
        titles=titles,
        location=request.location,
        locations=_planned_locations(request.location),
        lookback_days=30,
        target_postings=15,
    )
    return {"plan": plan, "search_attempt": 0, "plan_source": "deterministic"}


async def draft_plan(state: ScoutState) -> ScoutState:
    """Let the LLM choose the search strategy after intake is complete."""
    fallback = state["plan"]
    plan, source = await draft_search_plan(state["request"], fallback)
    return {"plan": plan, "plan_source": source}


def approve_search_plan(state: ScoutState) -> ScoutState:
    decision = interrupt({"search_plan": state["plan"].model_dump(mode="json")})
    if not isinstance(decision, dict) or decision.get("approve") is not True:
        return {"plan_approved": False}
    plan = validated_plan_update(state["plan"], decision.get("plan_updates", {}))
    return {"plan": plan, "request": plan.request,
            "plan_approved": True}


def validated_plan_update(plan: SearchPlan, updates: dict[str, Any]) -> SearchPlan:
    allowed = {"request", "titles", "locations", "location", "lookback_days", "target_postings"}
    if not isinstance(updates, dict) or set(updates) - allowed:
        raise ValueError("Unsupported search plan update")
    data = plan.model_dump()
    data.update(updates)
    request = HiringRequest.model_validate(data["request"])
    if "location" in updates:
        request = request.model_copy(update={"location": data["location"]})
        if "locations" not in updates or updates["locations"] == plan.locations:
            data["locations"] = _planned_locations(data["location"])
    elif request.location != plan.request.location:
        data["location"] = request.location
        if "locations" not in updates or updates["locations"] == plan.locations:
            data["locations"] = _planned_locations(request.location)
    if request.role != plan.request.role and ("titles" not in updates or updates["titles"] == plan.titles):
        data["titles"] = _planned_titles(request)
    data["request"] = request
    validated = SearchPlan.model_validate(data)
    if any(not isinstance(title, str) or not title.strip() or len(title) > 120
           for title in validated.titles):
        raise ValueError("Search titles must be nonempty and at most 120 characters")
    if any(not isinstance(location, str) or not location.strip() or len(location) > 120
           for location in validated.locations):
        raise ValueError("Search locations must be nonempty and at most 120 characters")
    return validated


def route_plan_approval(state: ScoutState) -> Literal["approve", "fetch"]:
    return "approve" if state.get("approve_plan") else "fetch"


def route_approved(state: ScoutState) -> Literal["fetch", "end"]:
    return "fetch" if state.get("plan_approved") else "end"


def _role_matches(title: str, requested_role: str) -> bool:
    title_terms = set(re.findall(r"[a-z0-9]+", title.casefold()))
    role_terms = set(re.findall(r"[a-z0-9]+", requested_role.casefold()))
    if role_terms.issubset(title_terms):
        return True
    alias_key = requested_role.casefold()
    if "ai" in role_terms:
        alias_key = "ai"
    elif "ml" in role_terms:
        alias_key = "ml"
    aliases = {
        "ai": ({"artificial", "intelligence"}, {"machine", "learning"}),
        "ml": ({"machine", "learning"}, {"artificial", "intelligence"}),
    }
    remaining = role_terms - {"ai", "ml"}
    return any(alias.issubset(title_terms) and remaining.issubset(title_terms)
               for alias in aliases.get(alias_key, ()))


def _in_location(place: str, location: str) -> bool:
    groups = {
        "us": ("us", "usa", "u.s.", "united states", "united states of america"),
        "uk": ("uk", "united kingdom", "great britain", "england", "scotland", "wales", "northern ireland"),
    }
    place = place.casefold().strip()
    labels = (place,)
    if place in groups["us"]:
        labels = (*groups["us"], *"alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|district of columbia|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming".split("|"))
    elif place in {"uk", "united kingdom", "great britain"}:
        labels = groups["uk"]
    elif place in {"bangalore", "bengaluru"}:
        labels = ("bangalore", "bengaluru")
    return any(re.search(rf"(?<!\w){re.escape(label)}(?!\w)", location, re.I) for label in labels)


async def _fetch_postings(state: ScoutState) -> ScoutState:
    raw = state.get("candidate_postings", [])
    try:
        attempt = state.get("search_attempt", 0)
        metrics = current_metrics()
        if metrics:
            metrics.record_search_attempt(retry=attempt > 0)
        titles = state["plan"].titles
        locations = state["plan"].locations or [state["plan"].location]
        query = titles[min(attempt, len(titles) - 1)]
        queries = [query]
        search_location = locations[min(attempt, len(locations) - 1)]
        if not raw and state.get("live_source"):
            if attempt > 0 and attempt == state.get("live_max_searches", 1) - 1:
                queries = titles[attempt:] or [query]
            kwargs = {"work_mode": state["request"].work_mode} if state["request"].work_mode else {}
            results = await asyncio.gather(*[
                search_postings_with_model(variant, search_location,
                                           state["plan"].lookback_days, **kwargs)
                for variant in queries
            ], return_exceptions=True)
            failures = [item for item in results if isinstance(item, Exception)]
            raw = [posting for item in results if isinstance(item, list) for posting in item]
            if not raw and failures:
                raise failures[0]
        normalized = normalize_postings(raw)[:MAX_ANALYSIS_POSTINGS]
        postings = []
        rejected: Counter[str] = Counter(state.get("filter_reasons", {}))
        for item in normalized:
            try:
                posting = JobPosting.model_validate(item)
                title_terms = set(re.findall(r"[a-z0-9]+", posting.title.casefold()))
                role_match = _role_matches(posting.title, state["request"].role)
                query_match = any(set(re.findall(r"[a-z0-9]+", variant.casefold())).issubset(title_terms)
                                  for variant in queries)
                if not role_match and (not state.get("live_source") or not query_match):
                    rejected["title"] += 1
                    continue
                if state.get("live_source"):
                    if posting.posted_at is None or not 0 <= (date.today() - posting.posted_at).days <= state["plan"].lookback_days:
                        rejected["date"] += 1
                        continue
                    if not any(_in_location(place, posting.location or "") for place in locations[:attempt + 1]):
                        rejected["location"] += 1
                        continue
                level = state["request"].seniority
                if level:
                    aliases = {"senior": "senior|sr", "junior": "junior|jr", "mid": "mid|intermediate"}
                    pattern = aliases.get(level.casefold(), re.escape(level))
                    if not re.search(rf"\b(?:{pattern})\b", posting.title, re.I):
                        rejected["seniority"] += 1
                        continue
                mode = state["request"].work_mode
                if mode:
                    details = f"{posting.title} {posting.description or ''}".casefold()
                    indicators = {"remote": ("remote",), "hybrid": ("hybrid",),
                                  "on-site": ("on-site", "onsite", "in office", "in-office")}
                    if mode == "on-site":
                        if "remote" in details or "hybrid" in details:
                            rejected["work_mode"] += 1
                            continue
                    elif not any(word in details for word in indicators[mode]):
                        rejected["work_mode"] += 1
                        continue
                postings.append(posting)
            except ValueError:
                rejected["invalid"] += 1
                continue
        previous = state.get("postings", []) if state.get("live_source") else []
        combined = normalize_postings(
            [item.model_dump(mode="json") for item in previous]
            + [item.model_dump(mode="json") for item in postings]
        )
        if metrics and (state.get("live_source") or attempt == 0):
            current_candidates = len(normalized)
            duplicate_count = max(
                (len(raw) if isinstance(raw, list) else 0) - current_candidates, 0
            ) + max(len(previous) + len(postings) - len(combined), 0)
            metrics.record_postings(
                fetched=len(raw) if isinstance(raw, list) else 0,
                deduplicated=duplicate_count,
            )
        record_event("posting_fetch", attempt=state.get("search_attempt", 0) + 1,
                     postings=len(combined), status="ok")
        if metrics:
            metrics.postings_accepted = len(combined)
        return {"postings": [JobPosting.model_validate(item) for item in combined],
                "fetch_error": None, "filter_reasons": dict(rejected)}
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


async def fetch_postings(state: ScoutState) -> ScoutState:
    attempt = state.get("search_attempt", 0) + 1
    record_event("fetch_started", attempt=attempt, status="running")
    with observation("scout.fetch_postings", search_attempt=attempt):
        return await _fetch_postings(state)


def route_after_fetch(state: ScoutState) -> Literal["broaden", "analyze"]:
    if not state.get("live_source") and "candidate_postings" in state:
        return "analyze"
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
    # LangGraph executes Send fan-out branches concurrently. Fifty is a
    # deliberate safety margin below the 200-posting context rule.
    batches = [postings[index:index + ANALYSIS_BATCH_SIZE]
               for index in range(0, len(postings), ANALYSIS_BATCH_SIZE)] or [[]]
    return [Send("analyze_batch", {
        "batch_index": index, "batch_postings": batch,
        "request": state["request"], "live_source": state.get("live_source", False),
    }) for index, batch in enumerate(batches)]


async def _analyze_batch(state: dict[str, Any]) -> ScoutState:
    reviews = []
    postings = [item.model_dump(mode="json") for item in state["batch_postings"]]
    note = None
    # Analyze both live and caller-supplied postings. Live mode enables
    # salary recovery, but evidence should receive the same LLM skill review.
    if postings:
        if state["live_source"]:
            await recover_salary_fields(postings)
        skills, note = await assess_posting_batch(
            postings, state["request"].role, state["request"].location, reviews=reviews
        )
        for index, names in skills.items():
            postings[index]["llm_skills"] = names
    record_event("analysis_batch", batch=state["batch_index"], postings=len(postings),
                 status="fallback" if note and "failed" in note else "ok")
    return {"analysis_results": [{
        "index": state["batch_index"], "postings": postings, "note": note, "reviews": reviews,
    }]}


async def analyze_batch(state: dict[str, Any]) -> ScoutState:
    record_event("analysis_started", batch=state["batch_index"], status="running")
    with observation("scout.analyze_batch", batch_index=state["batch_index"],
                     posting_count=len(state["batch_postings"])):
        result = await _analyze_batch(state)
    metrics = current_metrics()
    if metrics and result["analysis_results"][0].get("note"):
        metrics.fallbacks += 1
    return result


def merge_analysis(state: ScoutState) -> ScoutState:
    results = sorted(state["analysis_results"], key=lambda item: item["index"])
    raw_postings = [posting for batch in results for posting in batch["postings"]]
    metrics = calculate_market_metrics(
        raw_postings,
        state["request"].currency,
        recent_days=state["plan"].lookback_days,
    )
    metrics["llm_batch_reviews"] = [
        {"batch": batch["index"], **review} for batch in results for review in batch.get("reviews", [])
    ]
    metrics["analysis_batches"] = len(results)
    metrics["analysis_batch_size"] = ANALYSIS_BATCH_SIZE
    metrics["llm_reviewed_postings"] = sum(len(batch["postings"]) for batch in results)
    metrics["analysis_dimensions"] = ["demand", "compensation", "skills"]
    return {"metrics": metrics, "analysis_batches": len(results),
            "postings": [JobPosting.model_validate(row) for row in raw_postings]}


async def _write_brief(state: ScoutState) -> ScoutState:
    metrics = state["metrics"]
    count = metrics["posting_count"]
    confidence_thresholds = {
        "High": "at least 50 supporting postings and at least 75% coverage of the relevant sample",
        "Medium": "at least 15 supporting postings and at least 30% coverage of the relevant sample",
        "Low": "otherwise; directional only",
    }

    def evidence_confidence(support: int, denominator: int | None = None) -> str:
        denominator = count if denominator is None else denominator
        coverage = support / denominator if denominator else 0
        if support >= 50 and coverage >= 0.75:
            return "High"
        return "Medium" if support >= 15 and coverage >= 0.30 else "Low"

    dated = metrics["dated_posting_count"]
    named = metrics["named_employer_posting_count"]
    middle = metrics["middle_50_salary"]
    currency = metrics["salary_currency"]
    salary_band = (
        f"{currency or 'Unspecified currency'} {middle[0]:,.0f}–{middle[1]:,.0f} per year"
        + (f" (provisional: {metrics['disclosed_salary_count']} disclosed ads)"
           if metrics["disclosed_salary_count"] < 15 else "")
        if middle
        else "Insufficient disclosed salary data"
    )
    # A one-off mention is useful as evidence, but is not a safe requirement
    # to lead a job description with.
    minimum_skill_support = max(3, (count + 9) // 10)
    top_skills = [skill for skill, support in metrics["top_skills"][:5]
                  if support >= minimum_skill_support]
    top_skill_count = metrics["top_skills"][0][1] if metrics["top_skills"] else 0
    metrics["confidence_thresholds"] = confidence_thresholds
    assumptions = [
        "Confidence describes each insight's evidence: High requires 50 supporting ads and at least 75% coverage; "
        "Medium requires 15 supporting ads and at least 30% coverage; otherwise the insight is Low. Sparse fields limit generalization.",
        "Pay statistics use range midpoints in one currency, annualized at 2,080 hours or 12 months per year.",
        f"Recommended skills require at least {minimum_skill_support} supporting postings (minimum three and approximately 10% of this sample).",
    ]
    if state.get("plan_source") == "llm":
        assumptions.append("The search plan was drafted by the LLM and validated against bounded plan constraints.")
    elif state.get("plan_source") == "deterministic_fallback":
        assumptions.append("The LLM search planner was unavailable; a bounded deterministic plan was used.")
    if count < state["plan"].target_postings:
        attempts = state.get("search_attempt", 0) + 1
        assumptions.append(
            f"Fewer postings than target were found: only {count} relevant postings after {attempts} search attempt(s), "
            "including up to two broadened retries; the brief continues with the available evidence."
        )
    if len(state.get("candidate_postings", [])) > MAX_ANALYSIS_POSTINGS:
        assumptions.append(
            f"Input was capped at {MAX_ANALYSIS_POSTINGS} postings to keep analysis bounded."
        )
    if not metrics["disclosed_salary_count"]:
        assumptions.append("No reliable disclosed salary data was available.")
    if count and not top_skills:
        assumptions.append("No skill met the minimum evidence threshold for a job-description recommendation.")
    if state.get("live_source") and not count:
        quota = adzuna_quota_status()
        if not quota["available"]:
            assumptions.append(
                f"Adzuna's local {quota['window']} quota was exhausted during this search; "
                "other configured sources did not yield matching postings."
            )
        if state.get("filter_reasons"):
            reasons = ", ".join(f"{name}: {total}" for name, total in
                                sorted(state["filter_reasons"].items()))
            assumptions.append(f"Fetched records excluded by validation or relevance filters: {reasons}.")
    assumptions.append(
        f"Market analysis used {len(state.get('analysis_results', []))} parallel batch(es); "
        "demand and compensation figures were calculated from normalized postings, while the LLM reviewed skills and qualitative notes."
    )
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
    active = metrics["recent_posting_count"]
    employers = metrics["employer_count"]
    outlook = "Insufficient evidence" if not count else "Competitive"
    if count and active >= 100 and employers >= 5:
        outlook = "Hard to fill"
    elif count >= 15 and dated == count and active / count <= 0.2 and 0 < employers <= 3 and named == count:
        outlook = "Favourable"
    outlook_reason = (f"Demand proxy: {active} recent ads among {count} postings and {employers} identified employers; "
                      "candidate supply and time to hire were not measured.")
    if count < 15:
        outlook_reason = ("No relevant postings survived retrieval and filtering; market competition cannot be assessed."
                          if not count else
                          "Provisional default: too few postings to assess competition or candidate supply.")
    brief = MarketBrief(
        summary=(
            f"The jobs source was unavailable for {state['request'].role} in {state['request'].location}, so this run cannot assess the market. "
            "Retry after the source recovers."
            if state.get("fetch_error") and count == 0
            else (
                f"The search found {count} relevant postings for {state['request'].role} "
                f"in {state['request'].location}, {metrics['recent_posting_count']} posted within "
                f"the final {state['plan'].lookback_days}-day window. "
                + (f"Median disclosed pay was {currency} {metrics['median_salary']:,.0f} per year. "
                   if metrics["median_salary"] is not None else
                   "Pay disclosure was too limited for a reliable salary band. ")
                + "Candidate supply was not measured."
            )
        ),
        insights=[
            MarketInsight(
                finding=(f"{metrics['recent_posting_count']} postings were posted in the final "
                         f"{state['plan'].lookback_days}-day window."),
                confidence=evidence_confidence(dated),
                supporting_postings=dated,
                rationale=f"{dated} of {count} postings had usable dates.",
            ),
            MarketInsight(
                finding="Top hiring employers: " + (", ".join(f"{name} ({n})" for name, n in metrics["top_employer_counts"].items()) or "not available") + ".",
                confidence=evidence_confidence(named),
                supporting_postings=named,
                rationale="Employer names were counted once per posting.",
            ),
            MarketInsight(
                finding=f"{metrics['advertised_pay_share']:.0%} of postings include pay figures; {metrics['disclosed_salary_share']:.0%} have comparable ranges.",
                confidence=evidence_confidence(metrics["advertised_pay_count"]),
                supporting_postings=metrics["advertised_pay_count"],
                rationale=f"{metrics['advertised_pay_count']} of {count} ads had pay figures; {metrics['disclosed_salary_count']} had valid comparable ranges. Predicted and missing salaries were excluded.",
            ),
            MarketInsight(
                finding=(f"Median disclosed pay: {currency} {metrics['median_salary']:,.0f} per year."
                         if metrics["median_salary"] is not None else "No reliable disclosed salary median."),
                confidence=evidence_confidence(metrics["disclosed_salary_count"]),
                supporting_postings=metrics["disclosed_salary_count"],
                rationale="Annualized midpoint of each valid salary range in one currency.",
            ),
            MarketInsight(
                finding=("Most requested skills: " + ", ".join(f"{skill} ({n})" for skill, n in metrics["top_skills"][:5]) + "."
                         if metrics["top_skills"] else "No recurring skills were identified."),
                confidence=evidence_confidence(top_skill_count),
                supporting_postings=top_skill_count,
                rationale="Counts are unique postings per skill. Support and confidence refer to the leading skill.",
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
    if not count:
        brief.insights = [MarketInsight(
            finding="No relevant postings were available, so the market evidence is insufficient.",
            confidence="Low",
            supporting_postings=0,
            rationale="No posting records survived source retrieval, relevance filtering, and deduplication.",
        )]
    elif state.get("live_source"):
        brief, synthesis_note = await synthesize_brief(brief, state["request"])
        if synthesis_note:
            brief.run_notes.assumptions.append(synthesis_note)
    if count:
        score("brief.evidence_available", min(count / state["plan"].target_postings, 1.0))
    return {"brief": brief.model_copy(update={"markdown": render_markdown(brief)})}


async def write_brief(state: ScoutState) -> ScoutState:
    record_event("brief_started", status="running")
    with observation("scout.write_brief", posting_count=state["metrics"]["posting_count"]):
        return await _write_brief(state)


def build_scout_graph(checkpointer=None, store=None):
    graph = StateGraph(ScoutState)
    graph.add_node("intake", intake_request)
    graph.add_node("assess", assess_request)
    graph.add_node("clarify", clarify)
    graph.add_node("plan", plan_search)
    graph.add_node("draft_plan", draft_plan)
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
    graph.add_edge("plan", "draft_plan")
    graph.add_conditional_edges("draft_plan", route_plan_approval, {"approve": "approve", "fetch": "fetch"})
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
    async def intake_plan(state):
        baseline = plan_search(state)
        plan, _ = await draft_search_plan(state["request"], baseline["plan"])
        return {"result": ScoutIntake(status="search_planned", questions=[], plan=plan)}

    graph.add_node("plan", intake_plan)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "assess")
    graph.add_conditional_edges("assess", route_request, {"clarify": "clarify", "plan": "plan"})
    graph.add_edge("clarify", END)
    graph.add_edge("plan", END)
    return graph.compile()
