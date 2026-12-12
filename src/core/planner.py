from typing import Any, Dict, List


class Planner:
    """Decomposes user objectives into structured, executable steps."""

    async def create_plan(self, goal: str) -> List[Dict[str, Any]]:
        return [
            {"step": 1, "tool": "web_search", "input": goal},
            {"step": 2, "tool": "summarize", "input": f"Summarize findings for: {goal}"},
        ]
