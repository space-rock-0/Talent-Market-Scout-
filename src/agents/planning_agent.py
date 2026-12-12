from typing import Any, Dict
from src.agents.base_agent import BaseAgent
from src.core.planner import Planner


class PlanningAgent(BaseAgent):
    """Decomposes high-level goals into structured DAG/ordered task steps."""

    def __init__(self, name: str = "PlanningAgent"):
        super().__init__(name)
        self.planner = Planner()

    async def think(self, observation: Any) -> Dict[str, Any]:
        steps = await self.planner.create_plan(str(observation))
        return {"steps": steps}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return decision["steps"]
