from langgraph.types import Command
import asyncio

from src.core.scout_state import HiringRequest
from src.workflows.scout_graph import build_scout_graph, _role_matches, _planned_titles, _in_location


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


def test_extreme_input_is_capped_without_crashing():
    postings = [
        {"title": "Data Analyst", "location": "Berlin", "url": f"https://jobs/{index}"}
        for index in range(1205)
    ]
    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": HiringRequest(role="Data Analyst", location="Berlin"),
         "candidate_postings": postings},
        config={"configurable": {"thread_id": "cap-test"}},
    ))
    assert state["brief"].run_notes.postings_analysed == 1000
    assert len(state["brief"].sources) == 1000
    assert any("capped at 1000" in note for note in state["brief"].run_notes.assumptions)


def test_incomplete_clarification_answer_pauses_again_then_completes():
    graph = build_scout_graph()
    config = {"configurable": {"thread_id": "vague-answer-test"}}
    asyncio.run(graph.ainvoke(
        {"request": HiringRequest(role="Engineer", location="Texas")}, config=config
    ))
    second_pause = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["software"]}), config=config
    ))
    assert "__interrupt__" in second_pause
    assert len(second_pause["__interrupt__"][0].value["questions"]) == 1
    completed = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["Austin"]}), config=config
    ))
    assert completed["brief"].run_notes.answers_given == ["software", "Austin"]
    assert completed["request"].role == "software Engineer"
    assert completed["request"].location == "Austin"
    assert completed["brief"].metrics["posting_count"] == 0
    assert completed["brief"].hiring_outlook.label == "Insufficient evidence"


def test_vague_answer_reprompts_and_full_title_is_preserved():
    graph = build_scout_graph()
    config = {"configurable": {"thread_id": "vague-reprompt-test"}}
    asyncio.run(graph.ainvoke(
        {"request": HiringRequest(role="Engineer", location="Texas")}, config=config
    ))
    paused = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["Engineer", "Texas"]}), config=config
    ))
    assert len(paused["__interrupt__"][0].value["questions"]) == 2
    paused = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["Software Developer", "not sure"]}), config=config
    ))
    assert len(paused["__interrupt__"][0].value["questions"]) == 1
    completed = asyncio.run(graph.ainvoke(
        Command(resume={"answers": ["no preference"]}), config=config
    ))
    assert completed["request"].role == "Software Developer"
    assert completed["request"].location == "Texas"
    assert completed["clarification_answers"] == ["Software Developer", "no preference"]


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


def test_ai_aliases_and_us_market_are_not_filtered_out():
    assert _role_matches("Artificial Intelligence Engineer", "AI")
    assert _role_matches("Machine Learning Engineer", "AI")
    from src.tools.job_postings import JobPostingsTool
    assert JobPostingsTool._country_for_location("US") == "us"
    assert JobPostingsTool._is_us_location("US")


def test_bangalore_bengaluru_location_alias():
    assert _in_location("Bangalore", "Bengaluru, Karnataka, India")
    assert _in_location("Bengaluru", "Bangalore, Karnataka, India")


def test_one_off_skill_is_reported_but_not_recommended():
    postings = [{"title": "Data Analyst", "url": f"https://jobs.example/{i}",
                 "description": "SQL" if i == 0 else ""} for i in range(20)]
    state = asyncio.run(build_scout_graph().ainvoke({
        "request": HiringRequest(role="Data Analyst", location="London"),
        "candidate_postings": postings,
    }, config={"configurable": {"thread_id": "rare-skill-test"}}))
    assert ("SQL", 1) in state["brief"].metrics["top_skills"]
    assert state["brief"].recommendations.top_skills == []


def test_compound_ai_engineer_plan_expands_to_common_search_terms():
    titles = _planned_titles(HiringRequest(role="AI ENGINEER", location="US"))
    assert titles[:4] == [
        "AI ENGINEER",
        "artificial intelligence engineer",
        "machine learning engineer",
        "ai software engineer",
    ]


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


def test_live_shortfall_broadens_query_and_location_before_stopping(monkeypatch):
    calls = []

    async def fake_search(role, location, lookback_days):
        calls.append((role, location, lookback_days))
        return []

    monkeypatch.setattr("src.workflows.scout_graph.search_postings_with_model", fake_search)
    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": HiringRequest(role="Data Analyst", location="Berlin"),
         "live_source": True, "live_max_searches": 3},
        config={"configurable": {"thread_id": "broadening-test"}},
    ))

    assert calls == [
        ("Data Analyst", "Berlin", 30),
        ("business analyst", "Berlin metropolitan area", 60),
        ("business analyst", "Germany", 90),
    ]
    assert state["search_attempt"] == 2
    assert any("3 search attempt" in note for note in state["brief"].run_notes.assumptions)


def test_offline_shortfall_does_not_retry_supplied_postings(monkeypatch):
    calls = []

    async def fake_search(*args, **kwargs):
        calls.append((args, kwargs))
        return []

    monkeypatch.setattr("src.workflows.scout_graph.search_postings_with_model", fake_search)
    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": HiringRequest(role="Data Analyst", location="Berlin"),
         "candidate_postings": [{"title": "Data Analyst", "company": "Acme",
                                  "location": "Berlin", "url": "https://jobs.example/1"}]},
        config={"configurable": {"thread_id": "offline-no-retry"}},
    ))

    assert calls == []
    assert state["search_attempt"] == 0
    assert any("available evidence" in note for note in state["brief"].run_notes.assumptions)
