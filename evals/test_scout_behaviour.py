"""Assignment scenarios exercised against the whole scout graph."""

import asyncio

from langgraph.types import Command

from src.core.scout_state import HiringRequest, MarketBrief
from src.workflows.scout_graph import build_scout_graph


def run(graph, value, thread):
    return asyncio.run(graph.ainvoke(value, config={"configurable": {"thread_id": thread}}))


def test_clarification_trajectory_and_shortfall_disclosure():
    graph = build_scout_graph()
    paused = run(graph, {"request": HiringRequest(role="Engineer", location="Texas")}, "eval-hitl")
    questions = paused["__interrupt__"][0].value["questions"]
    assert len(questions) == 2
    state = run(graph, Command(resume={"answers": ["software", "Austin"]}), "eval-hitl")
    assert state["search_attempt"] == 2
    assert state["plan"].lookback_days == 90
    assert state["request"].location == "Austin"
    assert state["brief"].run_notes.answers_given == ["software", "Austin"]
    assert any("Fewer postings" in note for note in state["brief"].run_notes.assumptions)


def test_large_evidence_and_brief_are_consistent():
    postings = [
        {"title": "Data Analyst", "url": f"https://jobs.example/{i}",
         "company": "Acme", "description": "Postgres PostgreSQL Python",
         "salary_min": 30, "salary_max": 40, "salary_period": "hour",
         "salary_currency": "EUR"}
        for i in range(201)
    ]
    postings[1]["salary_is_predicted"] = True
    state = run(build_scout_graph(), {
        "request": HiringRequest(role="Data Analyst", location="Berlin", currency="EUR"),
        "candidate_postings": postings,
    }, "eval-large")
    brief = MarketBrief.model_validate_json(state["brief"].model_dump_json())
    assert state["analysis_batches"] == 5
    assert max(len(batch["postings"]) for batch in state["analysis_results"]) <= 50
    assert brief.run_notes.postings_analysed == 201
    assert brief.metrics["disclosed_salary_count"] == 200
    assert ["PostgreSQL", 201] in brief.metrics["top_skills"]
    assert ["SQL", 201] not in brief.metrics["top_skills"]
    assert "201" in brief.markdown


def test_vague_answer_and_missing_pay_degrade_cleanly():
    graph = build_scout_graph()
    run(graph, {"request": HiringRequest(role="Engineer", location="Texas")}, "eval-vague")
    state = run(graph, Command(resume={"answers": ["not sure", "no preference"]}), "eval-vague")
    brief = state["brief"]
    assert state["request"].role == "Engineer"
    assert brief.metrics["median_salary"] is None
    assert any("remained broad" in note for note in brief.run_notes.assumptions)
    assert any("No reliable disclosed salary" in note for note in brief.run_notes.assumptions)
