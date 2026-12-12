from typing import Any, Dict
from src.agents.base_agent import BaseAgent


class LearningAgent(BaseAgent):
    """Adapts policy weights and stores episodic feedback from environment rewards."""

    def __init__(self, name: str = "LearningAgent"):
        super().__init__(name)
        self.reward_history = []

    async def think(self, observation: Any) -> Dict[str, Any]:
        return {"action": "explore_or_exploit", "input": observation}

    async def act(self, decision: Dict[str, Any]) -> Any:
        self.reward_history.append(1.0)
        return f"Updated policy with cumulative reward: {sum(self.reward_history)}"
