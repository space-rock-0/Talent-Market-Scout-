from typing import List
from src.agents.base_agent import BaseAgent
from src.workflows.sequential_workflow import SequentialWorkflow
from src.orchestrators.base_orchestrator import BaseOrchestrator


class CrewAIOrchestrator(BaseOrchestrator):
    """Role-based multi-agent crew coordinator."""

    def __init__(self, crew: List[BaseAgent]):
        self.workflow = SequentialWorkflow(crew)

    async def orchestrate(self, task: str) -> str:
        return await self.workflow.run(task)
