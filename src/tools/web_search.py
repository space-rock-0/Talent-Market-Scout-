from typing import Any
from src.tools.base_tool import BaseTool


class WebSearchTool(BaseTool):
    name = "web_search"
    description = "Searches the web for real-time information."

    async def execute(self, input_data: Any) -> str:
        return f"[WebSearch Result] Top live results for '{input_data}'"
