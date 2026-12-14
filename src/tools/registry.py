from typing import Any, Dict
from src.tools.base_tool import BaseTool
from src.tools.web_search import WebSearchTool
from src.tools.sql_query import SQLQueryTool
from src.tools.calculator import CalculatorTool
from src.tools.weather import WeatherTool
from src.tools.function_tools.summarize_tool import SummarizeTool
from src.tools.job_postings import JobPostingsTool
from src.tools.public_job_sources import PublicJobSourcesTool


class ToolRegistry:
    """Central registry holding all executable tools and their JSON schemas."""

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self.register(WebSearchTool())
        self.register(SQLQueryTool())
        self.register(CalculatorTool())
        self.register(WeatherTool())
        self.register(SummarizeTool())
        self.register(JobPostingsTool())
        self.register(PublicJobSourcesTool())

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def list_schemas(self):
        return [t.schema() for t in self._tools.values()]

    async def invoke(self, name: str, input_data: Any) -> Any:
        if name not in self._tools:
            return f"Tool '{name}' not found in registry."
        return await self._tools[name].execute(input_data)
