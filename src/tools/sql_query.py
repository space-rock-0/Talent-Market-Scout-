import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any
from src.tools.base_tool import BaseTool


class SQLQueryTool(BaseTool):
    name = "sql_query"
    description = "Executes safe read-only SELECT queries against analytics database."

    async def execute(self, input_data: Any) -> str:
        query = str(input_data).strip()
        if not re.match(r"^(select|with|explain)\b", query, re.IGNORECASE) or ";" in query.rstrip(";"):
            return "Blocked: Only SELECT queries are permitted."
        database = os.getenv("SCOUT_SQLITE_PATH", "").strip()
        if not database:
            return "[SQL Unavailable] SCOUT_SQLITE_PATH is not configured."
        path = Path(database).expanduser().resolve()
        if not path.is_file():
            return f"[SQL Error] Database does not exist: {path}"
        try:
            uri = f"file:{path.as_posix()}?mode=ro"
            with sqlite3.connect(uri, uri=True) as connection:
                connection.row_factory = sqlite3.Row
                cursor = connection.execute(query)
                rows = [dict(row) for row in cursor.fetchmany(100)]
            return json.dumps({"rows": rows, "row_count": len(rows)}, default=str)
        except sqlite3.Error as exc:
            return f"[SQL Error] {type(exc).__name__}: query failed."
