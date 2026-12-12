from typing import List, Dict


class ConversationMemory:
    """Manages structured episodic chat transcripts."""

    def __init__(self):
        self.turns: List[Dict[str, str]] = []

    def append(self, role: str, content: str) -> None:
        self.turns.append({"role": role, "content": content})

    def get_history(self) -> List[Dict[str, str]]:
        return self.turns
