from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pathlib import Path
import json
import asyncio
import os
import secrets
import statistics
import time
from collections import defaultdict, deque
from weakref import WeakKeyDictionary
import aiosqlite
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.store.sqlite.aio import AsyncSqliteStore
from langgraph.types import Command
from src.api.schemas import ChatRequest, ChatResponse, ScoutResumeRequest, ScoutRunRequest
from src.agents.autonomous_agent import AutonomousAgent
from src.core.scout_state import HiringRequest, MarketBrief, ScoutIntake
from src.core.formatter import render_markdown
from src.core.checkpoint_serde import scout_serializer
from src.workflows.scout_graph import build_intake_graph, build_scout_graph, validated_plan_update
from observability.scout_metrics import ScoutRunMetrics
from observability.scout_events import set_trace_id
from observability.instrumentation import graph_config, set_current_metrics
from src.guardrails.input_checks import check_input_safety
from src.guardrails.output_checks import check_output_safety
from src.tools.public_job_sources import _configured_boards
from src.tools.adzuna_quota import adzuna_quota_status

load_dotenv()
app = FastAPI(title="Unified Agentic AI API", version="1.0.0")
_request_windows: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_headers_and_body_limit(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if request.method == "POST" and content_length:
        try:
            oversized = int(content_length) > 2_000_000
        except ValueError:
            return JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)
        if oversized:
            return JSONResponse({"detail": "Request body is too large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.middleware("http")
async def require_scout_token(request: Request, call_next):
    token = os.getenv("SCOUT_API_TOKEN", "")
    protected = request.url.path.startswith(("/scout/", "/chat")) and request.method == "POST"
    production = os.getenv("ENVIRONMENT", "development").casefold() in {"prod", "production"}
    if protected and production and not token:
        return JSONResponse({"detail": "Server authentication is not configured"}, status_code=503)
    if token and protected:
        supplied = request.headers.get("x-scout-token", "")
        if not secrets.compare_digest(token, supplied):
            return JSONResponse({"detail": "Scout access token required"}, status_code=401)
    rate_enabled = os.getenv("SCOUT_RATE_LIMIT_ENABLED", "").casefold() in {"1", "true", "yes"}
    if protected and rate_enabled:
        now = time.monotonic()
        key = request.client.host if request.client else "unknown"
        window = _request_windows[key]
        while window and now - window[0] >= 60:
            window.popleft()
        limit = max(1, int(os.getenv("SCOUT_RATE_LIMIT_PER_MINUTE", "30")))
        if len(window) >= limit:
            return JSONResponse(
                {"detail": "Rate limit exceeded; retry shortly"},
                status_code=429,
                headers={"Retry-After": "60"},
            )
        window.append(now)
    return await call_next(request)
agent = AutonomousAgent()
scout_graph = build_intake_graph()
_graphs = WeakKeyDictionary()
_graph_locks = WeakKeyDictionary()
_active_runs: dict[str, str] = {}


async def _get_full_graph():
    loop = asyncio.get_running_loop()
    if loop not in _graphs:
        lock = _graph_locks.setdefault(loop, asyncio.Lock())
        async with lock:
            if loop not in _graphs:
                directory = Path(os.getenv("SCOUT_DATA_DIR", "data"))
                directory.mkdir(parents=True, exist_ok=True)
                checkpoint_conn = await aiosqlite.connect(directory / "checkpoints.sqlite")
                store_conn = await aiosqlite.connect(directory / "preferences.sqlite")
                checkpointer = AsyncSqliteSaver(checkpoint_conn, serde=scout_serializer())
                preference_store = AsyncSqliteStore(store_conn)
                await checkpointer.setup()
                await preference_store.setup()
                await store_conn.commit()
                _graphs[loop] = (build_scout_graph(checkpointer, preference_store), preference_store)
    return _graphs[loop]


@app.get("/scout")
async def scout_page():
    return FileResponse(Path(__file__).with_name("scout_ui.html"))


@app.get("/metrics")
async def metrics_page():
    return FileResponse(Path(__file__).with_name("metrics_ui.html"))


@app.get("/metrics/prometheus", response_class=PlainTextResponse)
async def prometheus_metrics():
    """Expose a small dependency-free Prometheus scrape endpoint."""
    path = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs" / "scout_runs.jsonl"
    runs = []
    if path.exists():
        try:
            runs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()[-100:]]
        except (OSError, json.JSONDecodeError):
            runs = []
    def total(key: str) -> int:
        return sum(int(run.get(key) or 0) for run in runs if isinstance(run, dict))
    lines = [
        "# TYPE scout_runs_total counter",
        f"scout_runs_total {len(runs)}",
        "# TYPE scout_llm_calls_total counter",
        f"scout_llm_calls_total {total('llm_calls')}",
        "# TYPE scout_tokens_total counter",
        f"scout_tokens_total {total('total_tokens')}",
        "# TYPE scout_postings_accepted_total counter",
        f"scout_postings_accepted_total {total('postings_accepted')}",
        "# TYPE scout_fallbacks_total counter",
        f"scout_fallbacks_total {total('fallbacks')}",
    ]
    return "\n".join(lines) + "\n"


def _assert_safe_input(*values: str) -> None:
    safe, reason = check_input_safety(" ".join(values))
    if not safe:
        raise HTTPException(status_code=400, detail=f"Request blocked by guardrail: {reason}")


def _safe_brief(brief: MarketBrief) -> MarketBrief:
    def redact(value):
        if isinstance(value, str):
            return check_output_safety(value)[1]
        if isinstance(value, list):
            return [redact(item) for item in value]
        if isinstance(value, dict):
            return {redact(key): redact(item) for key, item in value.items()}
        return value

    safe = MarketBrief.model_validate(redact(brief.model_dump(mode="json")))
    _, markdown = check_output_safety(render_markdown(safe))
    return safe.model_copy(update={"markdown": markdown})


@app.post("/scout/intake", response_model=ScoutIntake)
async def scout_intake(request: HiringRequest) -> ScoutIntake:
    _assert_safe_input(request.role, request.location, request.seniority or "")
    state = await scout_graph.ainvoke({"request": request})
    return state["result"]


def _run_config(thread_id: str) -> dict:
    return graph_config(thread_id)


@app.post("/scout/run")
async def scout_run(request: ScoutRunRequest):
    _assert_safe_input(
        request.role, request.location, request.seniority or "",
        json.dumps(request.postings, default=str),
    )
    telemetry = ScoutRunMetrics()
    _active_runs[request.thread_id] = telemetry.trace_id
    set_current_metrics(telemetry)
    set_trace_id(telemetry.trace_id)
    graph, preference_store = await _get_full_graph()
    remembered_currency = None
    if request.user_id:
        preference = await preference_store.aget(("scout_preferences",), request.user_id)
        remembered_currency = preference.value.get("currency") if preference else None
    hiring_request = HiringRequest(
        role=request.role,
        location=request.location,
        seniority=request.seniority,
        work_mode=request.work_mode,
        currency=request.currency or remembered_currency,
    )
    if request.user_id and request.currency:
        await preference_store.aput(("scout_preferences",), request.user_id,
                                     {"currency": request.currency})
    state = await graph.ainvoke(
        {
            "request": hiring_request,
            "candidate_postings": request.postings,
            "live_source": request.live_source,
            "live_max_searches": request.live_max_searches,
            "approve_plan": request.approve_plan,
        },
        config=_run_config(request.thread_id),
    )
    if "__interrupt__" in state:
        interrupt_value = state["__interrupt__"][0].value
        if "search_plan" in interrupt_value:
            return {"status": "plan_approval", "thread_id": request.thread_id,
                    "plan": interrupt_value["search_plan"],
                    "observability": telemetry.finish("paused")}
        return {
            "status": "needs_clarification",
            "thread_id": request.thread_id,
            "questions": interrupt_value["questions"],
            "observability": telemetry.finish("paused"),
        }
    brief = _safe_brief(state["brief"])
    return {
        "status": "partial" if state.get("fetch_error") else "complete",
        "thread_id": request.thread_id,
        "brief": brief,
        "observability": telemetry.finish(
            "complete",
            postings=brief.run_notes.postings_analysed,
            analysis_batches=state.get("analysis_batches", 0),
        ),
    }


@app.post("/scout/run/{thread_id}/resume")
async def scout_resume(thread_id: str, request: ScoutResumeRequest):
    _assert_safe_input(*request.answers, json.dumps(request.plan_updates, default=str))
    graph, _ = await _get_full_graph()
    snapshot = await graph.aget_state(_run_config(thread_id))
    if not snapshot.next or not set(snapshot.next).intersection({"clarify", "approve"}):
        raise HTTPException(status_code=409, detail="No user action is pending for this thread")
    if "clarify" in snapshot.next and not request.answers:
        raise HTTPException(status_code=422, detail="Clarification answers are required")
    if "approve" in snapshot.next and request.approve is None:
        raise HTTPException(status_code=422, detail="Plan approval decision is required")
    if "approve" in snapshot.next:
        try:
            validated_plan_update(snapshot.values["plan"], request.plan_updates)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail="Invalid search plan update") from exc
    telemetry = ScoutRunMetrics()
    _active_runs[thread_id] = telemetry.trace_id
    set_current_metrics(telemetry)
    set_trace_id(telemetry.trace_id)
    state = await graph.ainvoke(
        Command(resume={"answers": request.answers} if "clarify" in snapshot.next else
                {"approve": request.approve, "plan_updates": request.plan_updates}),
        config=_run_config(thread_id),
    )
    if "__interrupt__" in state:
        interrupt_value = state["__interrupt__"][0].value
        if "search_plan" in interrupt_value:
            return {"status": "plan_approval", "thread_id": thread_id,
                    "plan": interrupt_value["search_plan"],
                    "observability": telemetry.finish("paused")}
        return {
            "status": "needs_clarification",
            "questions": interrupt_value["questions"],
            "observability": telemetry.finish("paused"),
        }
    if "brief" not in state:
        return {"status": "cancelled", "thread_id": thread_id,
                "observability": telemetry.finish("cancelled")}
    brief = _safe_brief(state["brief"])
    return {
        "status": "partial" if state.get("fetch_error") else "complete",
        "thread_id": thread_id,
        "brief": brief,
        "observability": telemetry.finish(
            "complete",
            postings=brief.run_notes.postings_analysed,
            analysis_batches=state.get("analysis_batches", 0),
        ),
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "unified-agentic-ai"}


@app.get("/scout/progress/{thread_id}")
async def scout_progress(thread_id: str):
    trace_id = _active_runs.get(thread_id)
    if not trace_id:
        raise HTTPException(status_code=404, detail="No active run for this thread")
    path = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs" / "scout_events.jsonl"
    stage = "plan"
    postings = None
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[-500:]:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("trace_id") != trace_id:
                continue
            if event.get("event") == "fetch_started":
                stage = "retrieve"
            elif event.get("event") == "posting_fetch":
                stage, postings = "retrieve", event.get("postings")
            elif event.get("event") in {"analysis_started", "analysis_batch"}:
                stage = "analyze"
            elif event.get("event") == "brief_started":
                stage = "brief"
    return {"stage": stage, "postings": postings}


@app.get("/tools/status")
async def tools_status():
    """Expose safe connection metadata for the tools dashboard, never secrets."""
    def configured(*names: str) -> bool:
        return all(os.getenv(name, "").strip() for name in names)

    def provider(name: str, status: str, detail: str, mode: str = "Parallel retrieval") -> dict:
        return {"name": name, "status": status, "detail": detail, "mode": mode}

    adzuna = adzuna_quota_status() if configured("ADZUNA_APP_ID", "ADZUNA_APP_KEY") else None
    tools = [
        provider("Adzuna", "quota_blocked" if adzuna and not adzuna["available"] else
                 "connected" if adzuna else "not_configured",
                 f"Local {adzuna['window']} quota reached; available after "
                 f"{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(adzuna['blocked_until']))}."
                 if adzuna and not adzuna["available"] else "Live job search and salary fields."),
        provider("JSearch / RapidAPI", "connected" if configured("JSEARCH_API_KEY") else "not_configured",
                 "Google Jobs-style aggregate search."),
        provider("Jooble", "connected" if configured("JOOBLE_API_KEY") else "not_configured",
                 "Supplemental public job search."),
        provider("USAJOBS", "connected" if configured("USAJOBS_API_KEY") else "not_configured",
                 "US government roles when the location is US."),
        provider("Greenhouse", "connected" if _configured_boards("GREENHOUSE_BOARDS") else "not_configured",
                 f"Public ATS boards configured: {len(_configured_boards('GREENHOUSE_BOARDS'))}."),
        provider("Lever", "connected" if _configured_boards("LEVER_BOARDS") else "not_configured",
                 f"Public ATS boards configured: {len(_configured_boards('LEVER_BOARDS'))}."),
        provider("Ashby", "connected" if _configured_boards("ASHBY_BOARDS") else "not_configured",
                 f"Public ATS boards configured: {len(_configured_boards('ASHBY_BOARDS'))}."),
        provider("Arbeitnow", "available", "Public job feed; no credential required."),
        provider("Remotive", "available", "Public remote job feed; no credential required."),
        provider("Groq LLM", "connected" if configured("GROQ_API_KEY") else "not_configured",
                 "Plan drafting, posting review, and narrative synthesis.", "LLM analysis"),
        provider("Open-Meteo", "available", "Weather context; no credential required.", "Utility tool"),
        provider("Web search", "connected" if configured("WEB_SEARCH_API_KEY") else "not_configured",
                 "Bing-compatible web search connector.", "Utility tool"),
    ]
    return {"tools": tools, "parallel_retrieval": True, "updated_at": time.time()}


@app.get("/tools", response_class=FileResponse)
async def tools_page():
    return FileResponse(Path(__file__).with_name("tools_ui.html"))


@app.get("/observability/local")
async def local_observability():
    """Return aggregate local run metrics for the in-app observability view."""
    path = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs" / "scout_runs.jsonl"
    runs: list[dict] = []
    if path.exists():
        try:
            for line in path.read_text(encoding="utf-8").splitlines()[-100:]:
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        runs.append(item)
                except json.JSONDecodeError:
                    continue
        except OSError:
            pass

    def values(key: str) -> list[float]:
        return [float(run[key]) for run in runs if isinstance(run.get(key), (int, float))]

    durations = values("duration_ms")
    totals = values("total_tokens")
    complete = sum(run.get("status") == "complete" for run in runs)
    return {
        "runs": runs,
        "summary": {
            "run_count": len(runs),
            "complete_count": complete,
            "partial_count": sum(run.get("status") == "partial" for run in runs),
            "failed_count": sum(run.get("status") not in {"complete", "partial", "paused"} for run in runs),
            "completion_rate": round(complete / len(runs), 4) if runs else None,
            "avg_duration_ms": round(statistics.mean(durations), 2) if durations else None,
            "p95_duration_ms": round(statistics.quantiles(durations, n=20, method="inclusive")[-1], 2) if len(durations) > 1 else (round(durations[0], 2) if durations else None),
            "avg_total_tokens": round(statistics.mean(totals), 2) if totals else None,
            "latest_trace_id": runs[-1].get("trace_id") if runs else None,
        },
    }


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    try:
        output = await agent.run(request.query)
        return ChatResponse(
            session_id=request.session_id,
            response=output,
            metadata={"mode": request.mode},
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The agent could not complete the request") from exc
