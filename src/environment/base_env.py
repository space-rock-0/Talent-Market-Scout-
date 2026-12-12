from abc import ABC, abstractmethod
from typing import Any, Tuple


class BaseEnvironment(ABC):
    @abstractmethod
    def reset(self) -> Any:
        pass

    @abstractmethod
    def step(self, action: Any) -> Tuple[Any, float, bool, dict]:
        pass
