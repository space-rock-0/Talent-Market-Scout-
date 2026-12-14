import re
from typing import Any
from src.tools.base_tool import BaseTool


class SummarizeTool(BaseTool):
    name = "summarize"
    description = "Condenses long text payloads into key takeaways."

    async def execute(self, input_data: Any) -> str:
        text = str(input_data)
        if len(text) <= 120:
            return f"[Summary] {text}"
        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
        summary = " ".join(sentences[:3])[:500].strip()
        return f"[Summary] {summary or text[:120].strip()}"
