from typing import Any, Dict
from src.agents.base_agent import BaseAgent
from src.core.reasoning import ReasoningEngine


class ReasoningAgent(BaseAgent):
    """Performs multi-step Chain-of-Thought / Tree-of-Thought logical deduction."""

    def __init__(self, name: str = "ReasoningAgent"):
        super().__init__(name)
        self.engine = ReasoningEngine()

    async def think(self, observation: Any) -> Dict[str, Any]:
        trace = await self.engine.reason(str(observation))
        return {"trace": trace}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return decision["trace"]
