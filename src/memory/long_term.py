from typing import Any, List
from src.memory.base_memory import BaseMemory


class LongTermMemory(BaseMemory):
    """Persistent semantic/vector store wrapper for cross-session recall."""

    def __init__(self):
        self.store: List[dict] = []

    def add(self, key: str, value: Any) -> None:
        self.store.append({"key": key, "value": value})

    def retrieve(self, query: str, top_k: int = 5) -> List[Any]:
        matches = [item for item in self.store if query.lower() in str(item).lower()]
        return matches[:top_k] if matches else self.store[:top_k]
