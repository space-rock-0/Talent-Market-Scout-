import asyncio
from src.agents.autonomous_agent import AutonomousAgent
from src.core.state import AgentState


def test_autonomous_agent_run():
    agent = AutonomousAgent()
    result = asyncio.run(agent.run("Summarize latest AI architecture trends"))
    assert "Summary" in result


def test_agent_state_validates_and_snapshots():
    state = AgentState(messages=[{"role": "user", "content": "hello"}])
    state.validate()
    assert state.snapshot()["messages"][0]["role"] == "user"


def test_agent_state_rejects_invalid_tool_call():
    state = AgentState(tool_calls=[{"input": "bad"}])
    try:
        state.validate()
    except ValueError as exc:
        assert "tool_calls" in str(exc)
    else:
        raise AssertionError("invalid tool call was accepted")
