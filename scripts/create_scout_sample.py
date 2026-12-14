"""Create one evidence-backed assessment sample; each run can spend one API hit."""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

from langgraph.types import Command

from src.core.scout_state import HiringRequest
from src.workflows.scout_graph import build_scout_graph


async def create_sample(case: str) -> None:
    graph = build_scout_graph()
    config = {"configurable": {"thread_id": f"sample-{case}-{uuid4()}"}}
    if case == "clear":
        request = HiringRequest(role="Data Analyst", location="Bangalore", currency="INR")
        answers = []
    else:
        request = HiringRequest(role="Engineer", location="Texas", currency="USD")
        answers = ["software", "Austin"]
    state = await graph.ainvoke({
        "request": request,
        "live_source": True,
        "live_max_searches": 1 if case == "clear" else 3,
    }, config=config)
    questions = []
    if "__interrupt__" in state:
        questions = state["__interrupt__"][0].value["questions"]
        state = await graph.ainvoke(Command(resume={"answers": answers}), config=config)
    brief = state["brief"]
    if not brief.sources:
        raise RuntimeError(f"{case} sample had no verified postings; existing sample files were preserved")
    folder = Path("samples") / case
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "brief.json").write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    (folder / "brief.md").write_text(brief.markdown, encoding="utf-8")
    (folder / "transcript.json").write_text(json.dumps({
        "request": request.model_dump(mode="json"),
        "questions": questions,
        "answers": answers,
        "source": sorted({source.source or "unknown" for source in brief.sources}),
        "plan": state["plan"].model_dump(mode="json"),
        "search_attempts": state.get("search_attempt", 0) + 1,
        "postings_analyzed": brief.run_notes.postings_analysed,
    }, indent=2), encoding="utf-8")
    print(f"{case}: {brief.run_notes.postings_analysed} postings; wrote {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=["clear", "ambiguous"])
    parser.add_argument("--confirm-live-call", action="store_true")
    args = parser.parse_args()
    if not args.confirm_live_call:
        parser.error("--confirm-live-call is required because this can spend an API hit")
    asyncio.run(create_sample(args.case))
