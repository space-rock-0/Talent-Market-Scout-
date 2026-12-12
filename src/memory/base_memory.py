from abc import ABC, abstractmethod
from typing import Any, List


class BaseMemory(ABC):
    @abstractmethod
    def add(self, key: str, value: Any) -> None:
        pass

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> List[Any]:
        pass
