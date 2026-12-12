from src.core.scout_state import HiringRequest
from src.workflows.scout_graph import build_intake_graph


def test_vague_request_needs_actionable_clarification():
    result = build_intake_graph().invoke(
        {"request": HiringRequest(role="Engineer", location="Texas")}
    )["result"]
    assert result.status == "needs_clarification"
    assert result.plan is None
    assert 1 <= len(result.questions) <= 3
    assert any("specialty" in question for question in result.questions)
