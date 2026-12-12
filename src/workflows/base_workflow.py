from abc import ABC, abstractmethod
from src.core.state import AgentState


class BaseWorkflow(ABC):
    @abstractmethod
    async def execute(self, state: AgentState) -> AgentState:
        pass
