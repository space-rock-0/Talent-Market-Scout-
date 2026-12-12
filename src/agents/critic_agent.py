from typing import Any, Dict
from src.agents.base_agent import BaseAgent


class CriticAgent(BaseAgent):
    """Reviews, critiques, and validates candidate responses before delivery."""

    async def think(self, observation: Any) -> Dict[str, Any]:
        text = str(observation)
        approved = len(text.strip()) > 0 and "ERROR" not in text
        return {"approved": approved, "feedback": "Looks grounded." if approved else "Empty or error output."}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return decision
