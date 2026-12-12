from typing import Any, List
from src.memory.base_memory import BaseMemory


class ShortTermMemory(BaseMemory):
    """In-context sliding window buffer for current session turns."""

    def __init__(self, max_items: int = 20):
        self.max_items = max_items
        self.buffer: List[Any] = []

    def add(self, key: str, value: Any) -> None:
        self.buffer.append({"key": key, "value": value})
        if len(self.buffer) > self.max_items:
            self.buffer.pop(0)

    def retrieve(self, query: str, top_k: int = 5) -> List[Any]:
        return self.buffer[-top_k:]
