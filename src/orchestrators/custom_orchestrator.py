from src.agents.planning_agent import PlanningAgent
from src.agents.execution_agent import ExecutionAgent
from src.agents.critic_agent import CriticAgent
from src.orchestrators.base_orchestrator import BaseOrchestrator


class CustomOrchestrator(BaseOrchestrator):
    """Plan -> Execute -> Critique closed-loop custom orchestrator."""

    def __init__(self):
        self.planner = PlanningAgent()
        self.executor = ExecutionAgent()
        self.critic = CriticAgent()

    async def orchestrate(self, task: str) -> dict:
        plan = await self.planner.run(task)
        execution = await self.executor.run({"tool": "web_search", "input": task})
        review = await self.critic.run(execution)
        return {"plan": plan, "execution": execution, "review": review}
