from fastapi.testclient import TestClient
import asyncio

from src.api.routes import app
from src.core.scout_state import HiringRequest
from src.workflows.scout_graph import build_scout_graph


def test_intake_preserves_constraints():
    request = {
        "role": "Data Analyst",
        "location": "Berlin",
        "seniority": "mid",
        "work_mode": "hybrid",
        "currency": "EUR",
    }
    response = TestClient(app).post("/scout/intake", json=request)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "search_planned"
    assert result["plan"]["request"]["currency"] == "EUR"
    assert result["plan"]["request"]["seniority"] == "mid"
    assert result["plan"]["request"]["work_mode"] == "hybrid"
    assert result["plan"]["titles"][0] == "Data Analyst"
    assert result["plan"]["locations"][0] == "Berlin"
    assert 1 <= result["plan"]["lookback_days"] <= 90
    assert result["plan"]["target_postings"] >= 1


def test_intake_rejects_blank_role():
    response = TestClient(app).post("/scout/intake", json={"role": " ", "location": "Berlin"})
    assert response.status_code == 422


def test_step_one_stores_complete_typed_request_in_graph_state():
    request = HiringRequest(
        role="Product Designer",
        location="Amsterdam",
        seniority="senior",
        work_mode="hybrid",
        currency="EUR",
    )

    state = asyncio.run(build_scout_graph().ainvoke(
        {"request": request, "candidate_postings": []},
        config={"configurable": {"thread_id": "typed-intake-test"}},
    ))

    assert state["intake_complete"] is True
    assert state["request"] == request
    assert isinstance(state["request"], HiringRequest)
