from typing import Any, Dict, List
from src.tools.registry import ToolRegistry


class Executor:
    """Executes ReAct steps and invokes tools through the central ToolRegistry."""

    def __init__(self):
        self.registry = ToolRegistry()

    async def execute_step(self, step: Dict[str, Any]) -> Any:
        tool_name = step.get("tool", "")
        tool_input = step.get("input", "")
        return await self.registry.invoke(tool_name, tool_input)

    async def execute_plan(self, plan: List[Dict[str, Any]]) -> str:
        outputs = []
        for step in plan:
            res = await self.execute_step(step)
            outputs.append(str(res))
        return " | ".join(outputs)
