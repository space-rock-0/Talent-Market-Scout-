from typing import Any, Dict
from src.agents.base_agent import BaseAgent


class ResearchAgent(BaseAgent):
    """Domain-specialized custom agent for deep literature & web synthesis."""

    async def think(self, observation: Any) -> Dict[str, Any]:
        return {"query": str(observation), "sources": ["web_search", "vector_memory"]}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return f"Synthesized research report for: {decision['query']}"
