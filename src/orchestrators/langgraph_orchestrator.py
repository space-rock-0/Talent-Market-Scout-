from src.core.state import AgentState
from src.workflows.graph import AgentGraphWorkflow
from src.orchestrators.base_orchestrator import BaseOrchestrator


class LangGraphOrchestrator(BaseOrchestrator):
    """Coordinates cyclic state-machine graphs using LangGraph semantics."""

    def __init__(self):
        self.graph = AgentGraphWorkflow()

    async def orchestrate(self, task: str) -> AgentState:
        state = AgentState(plan=[{"step": 1, "task": task}])
        return await self.graph.run(state)
