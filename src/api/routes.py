from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pathlib import Path
import json
import asyncio
import os
import secrets
from weakref import WeakKeyDictionary
import aiosqlite
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.store.sqlite.aio import AsyncSqliteStore
from langgraph.types import Command
from src.api.schemas import ChatRequest, ChatResponse, ScoutResumeRequest, ScoutRunRequest
from src.agents.autonomous_agent import AutonomousAgent
from src.core.scout_state import HiringRequest, MarketBrief, ScoutIntake, SearchPlan
from src.core.formatter import render_markdown
from src.core.checkpoint_serde import scout_serializer
from src.workflows.scout_graph import build_intake_graph, build_scout_graph
from observability.scout_metrics import ScoutRunMetrics
from observability.scout_events import set_trace_id
from src.guardrails.input_checks import check_input_safety
from src.guardrails.output_checks import check_output_safety

load_dotenv()
app = FastAPI(title="Unified Agentic AI API", version="1.0.0")


@app.middleware("http")
async def require_scout_token(request: Request, call_next):
    token = os.getenv("SCOUT_API_TOKEN", "")
    if token and request.url.path.startswith("/scout/") and request.method == "POST":
        supplied = request.headers.get("x-scout-token", "")
        if not secrets.compare_digest(token, supplied):
            return JSONResponse({"detail": "Scout access token required"}, status_code=401)
    return await call_next(request)
agent = AutonomousAgent()
scout_graph = build_intake_graph()
_graphs = WeakKeyDictionary()
_graph_locks = WeakKeyDictionary()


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


def _assert_safe_input(*values: str) -> None:
    safe, reason = check_input_safety(" ".join(values))
    if not safe:
        raise HTTPException(status_code=400, detail=f"Request blocked by guardrail: {reason}")


def _safe_brief(brief: MarketBrief) -> MarketBrief:
    _, redacted = check_output_safety(brief.model_dump_json())
    safe = MarketBrief.model_validate_json(redacted)
    _, markdown = check_output_safety(render_markdown(safe))
    return safe.model_copy(update={"markdown": markdown})


@app.post("/scout/intake", response_model=ScoutIntake)
async def scout_intake(request: HiringRequest) -> ScoutIntake:
    _assert_safe_input(request.role, request.location, request.seniority or "")
    state = await scout_graph.ainvoke({"request": request})
    return state["result"]


def _run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


@app.post("/scout/run")
async def scout_run(request: ScoutRunRequest):
    _assert_safe_input(
        request.role, request.location, request.seniority or "",
        json.dumps(request.postings, default=str),
    )
    telemetry = ScoutRunMetrics()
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
        allowed = {"titles", "location", "lookback_days", "target_postings"}
        if set(request.plan_updates) - allowed:
            raise HTTPException(status_code=422, detail="Unsupported search plan update")
        try:
            data = snapshot.values["plan"].model_dump()
            data.update(request.plan_updates)
            SearchPlan.model_validate(data)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail="Invalid search plan update") from exc
    telemetry = ScoutRunMetrics()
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
        raise HTTPException(status_code=500, detail=str(exc))
