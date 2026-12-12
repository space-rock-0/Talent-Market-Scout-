from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseTool(ABC):
    name: str = "base_tool"
    description: str = "Base tool interface"

    @abstractmethod
    async def execute(self, input_data: Any) -> Any:
        pass

    def schema(self) -> Dict[str, Any]:
        return {"name": self.name, "description": self.description}
