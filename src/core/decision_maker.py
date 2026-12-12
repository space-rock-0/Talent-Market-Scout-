from typing import Any, Dict, List


class DecisionMaker:
    """Selects optimal next action or tool based on state and utility scores."""

    def select_action(self, candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not candidates:
            return {"action": "noop"}
        return candidates[0]
