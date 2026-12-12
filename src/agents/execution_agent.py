from typing import Any, Dict
from src.agents.base_agent import BaseAgent
from src.core.executor import Executor


class ExecutionAgent(BaseAgent):
    """Executes atomic plan steps and invokes registered tools."""

    def __init__(self, name: str = "ExecutionAgent"):
        super().__init__(name)
        self.executor = Executor()

    async def think(self, observation: Any) -> Dict[str, Any]:
        return {"step": observation}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return await self.executor.execute_step(decision["step"])
