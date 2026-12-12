from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseProtocol(ABC):
    @abstractmethod
    async def send(self, target: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        pass
