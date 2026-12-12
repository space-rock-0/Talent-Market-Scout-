from typing import Any
from src.tools.base_tool import BaseTool


class SummarizeTool(BaseTool):
    name = "summarize"
    description = "Condenses long text payloads into key takeaways."

    async def execute(self, input_data: Any) -> str:
        text = str(input_data)
        return f"[Summary] {text[:120]}..." if len(text) > 120 else f"[Summary] {text}"
