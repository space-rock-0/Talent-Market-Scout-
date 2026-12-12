from typing import Any
from src.tools.base_tool import BaseTool


class WeatherTool(BaseTool):
    name = "weather"
    description = "Retrieves current weather forecast for a specified city."

    async def execute(self, input_data: Any) -> str:
        return f"[Weather] {input_data}: 27°C, Clear Sky"
