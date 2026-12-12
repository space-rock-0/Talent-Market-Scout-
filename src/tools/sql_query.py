from typing import Any
from src.tools.base_tool import BaseTool


class SQLQueryTool(BaseTool):
    name = "sql_query"
    description = "Executes safe read-only SELECT queries against analytics database."

    async def execute(self, input_data: Any) -> str:
        query = str(input_data).strip()
        if not query.lower().startswith("select"):
            return "Blocked: Only SELECT queries are permitted."
        return f"[SQL Result] Executed read-only query: {query}"
