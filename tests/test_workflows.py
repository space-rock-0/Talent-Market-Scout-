import asyncio
from src.agents.reasoning_agent import ReasoningAgent
from src.workflows.sequential_workflow import SequentialWorkflow


def test_sequential_workflow():
    wf = SequentialWorkflow([ReasoningAgent("R1"), ReasoningAgent("R2")])
    out = asyncio.run(wf.run("Verify system invariants"))
    assert "Verified logical path" in out
