from abc import ABC, abstractmethod
from typing import Any


class BaseOrchestrator(ABC):
    @abstractmethod
    async def orchestrate(self, task: str) -> Any:
        pass
