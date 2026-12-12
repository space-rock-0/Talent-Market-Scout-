from langgraph.types import Command
import asyncio

from src.core.scout_state import HiringRequest
from src.workflows.scout_graph import build_scout_graph


def test_ambiguous_request_pauses_and_resumes_on_same_thread():
    graph = build_scout_graph()
    config = {"configurable": {"thread_id": "hitl-test"}}
    paused = asyncio.run(graph.ainvoke(
        {"request": HiringRequest(role="Engineer", location="Texas")},
        config=config,
    ))

    assert "__interrupt__" in paused
    assert len(paused["__interrupt__"][0].value["questions"]) == 2

    completed = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["software", "Austin"]}), config=config
    ))
    assert completed["request"].role == "software Engineer"
    assert completed["request"].location == "Austin"
    assert completed["brief"].run_notes.answers_given == ["software", "Austin"]
    assert "Q:" in completed["brief"].markdown
    assert "Austin" in completed["brief"].markdown


def test_clear_request_creates_brief_and_batches_large_inputs():
    postings = [
        {
            "title": "Data Analyst",
            "company": f"Company {index % 5}",
            "location": "Berlin",
            "url": f"https://jobs/{index}",
            "description": "Python SQL PostgreSQL",
            "salary_min": 60_000,
            "salary_max": 80_000,
            "salary_currency": "EUR",
            "salary_period": "year",
        }
        for index in range(201)
    ]
    state = asyncio.run(build_scout_graph().ainvoke(
        {
            "request": HiringRequest(role="Data Analyst", location="Berlin"),
            "candidate_postings": postings,
        },
        config={"configurable": {"thread_id": "large-test"}},
    ))

    assert state["analysis_batches"] == 5
    assert max(len(batch["postings"]) for batch in state["analysis_results"]) <= 50
    assert state["brief"].run_notes.postings_analysed == 201
    assert state["brief"].hiring_outlook.label in {
        "Favourable",
        "Competitive",
        "Hard to fill",
    }
    assert "## Summary" in state["brief"].markdown
    assert len(state["brief"].sources) == 201


def test_irrelevant_titles_are_not_counted():
    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": HiringRequest(role="Data Analyst", location="Berlin"),
         "candidate_postings": [
             {"title": "Data Analyst", "url": "https://jobs.example/1"},
             {"title": "Civil Engineer", "url": "https://jobs.example/2"},
         ]},
        config={"configurable": {"thread_id": "relevance-test"}},
    ))
    assert state["brief"].metrics["posting_count"] == 1
    assert state["brief"].sources[0].url == "https://jobs.example/1"


def test_live_run_defaults_to_one_search_attempt(monkeypatch):
    calls = []

    async def fake_search(role, location, lookback_days):
        calls.append((role, location, lookback_days))
        return []

    monkeypatch.setattr("src.workflows.scout_graph.search_postings_with_model", fake_search)
    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": HiringRequest(role="Data Analyst", location="London"),
         "live_source": True, "live_max_searches": 1},
        config={"configurable": {"thread_id": "quota-test"}},
    ))
    assert len(calls) == 1
    assert state["search_attempt"] == 0
    assert any("1 search attempt" in note for note in state["brief"].run_notes.assumptions)
