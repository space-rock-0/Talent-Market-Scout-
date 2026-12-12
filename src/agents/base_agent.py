from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from src.core.state import AgentState


class BaseAgent(ABC):
    """Abstract base class implementing the shared think -> act -> observe contract."""

    def __init__(self, name: str, config: Optional[Dict[str, Any]] = None):
        self.name = name
        self.config = config or {}
        self.state = AgentState()

    @abstractmethod
    async def think(self, observation: Any) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def act(self, decision: Dict[str, Any]) -> Any:
        pass

    async def observe(self, result: Any) -> None:
        self.state.history.append({"agent": self.name, "observation": result})

    async def run(self, user_input: str) -> str:
        self.state.validate()
        self.state.add_message("user", user_input)
        thought = await self.think(user_input)
        result = await self.act(thought)
        await self.observe(result)
        self.state.validate()
        return str(result)
