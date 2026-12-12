from typing import Any, Dict, List
from src.agents.base_agent import BaseAgent


class CollaborativeAgent(BaseAgent):
    """Coordinates multi-agent peer communication via A2A protocol."""

    def __init__(self, name: str = "CollaborativeAgent", peers: List[str] = None):
        super().__init__(name)
        self.peers = peers or []

    async def think(self, observation: Any) -> Dict[str, Any]:
        return {"delegate_to": self.peers, "payload": observation}

    async def act(self, decision: Dict[str, Any]) -> Any:
        return f"Broadcasted task to peers {decision['delegate_to']}: {decision['payload']}"
