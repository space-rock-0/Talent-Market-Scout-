import asyncio
import httpx
from src.tools.base_tool import BaseTool
from src.tools.calculator import CalculatorTool
from src.tools.registry import ToolRegistry
from src.tools.sql_query import SQLQueryTool
from src.tools.weather import WeatherTool
from src.tools.web_search import WebSearchTool
from src.tools.function_tools.summarize_tool import SummarizeTool
from src.tools.job_postings import JobPostingsTool, search_job_postings
from src.services.tool_calling import search_postings_with_model


def test_tool_registry_execution():
    registry = ToolRegistry()
    res = asyncio.run(registry.invoke("calculator", "12 + 30"))
    assert res == "42"


def test_base_tool_schema_and_offline_tools(sample_query):
    tools = [
        CalculatorTool(),
        SQLQueryTool(),
        WeatherTool(),
        WebSearchTool(),
        SummarizeTool(),
        JobPostingsTool(),
    ]
    assert all(isinstance(tool, BaseTool) for tool in tools)
    assert {tool.schema()["name"] for tool in tools} == {
        "calculator",
        "sql_query",
        "weather",
        "web_search",
        "summarize",
        "job_postings",
    }
    assert asyncio.run(WebSearchTool().execute(sample_query)).startswith(
        "[WebSearch Result]"
    )
    assert asyncio.run(SummarizeTool().execute(sample_query)) == (
        f"[Summary] {sample_query}"
    )


def test_sql_tool_blocks_non_select_queries():
    result = asyncio.run(SQLQueryTool().execute("DELETE FROM candidates"))
    assert result == "Blocked: Only SELECT queries are permitted."


def test_weather_tool_returns_deterministic_stub():
    result = asyncio.run(WeatherTool().execute("Hyderabad"))
    assert result.startswith("[Weather] Hyderabad:")


def test_job_postings_tool_normalizes_and_deduplicates():
    postings = [
        {
            "title": " Data Analyst ",
            "company": "Acme",
            "location": "Berlin",
            "url": "https://x/1",
        },
        {
            "title": "Data Analyst",
            "company": "Acme",
            "location": "Berlin",
            "url": "https://x/1",
        },
        {"title": "", "company": "Acme"},
    ]
    result = asyncio.run(JobPostingsTool().execute(postings))
    assert len(result) == 1
    assert result[0]["title"] == "Data Analyst"
    assert result[0]["company"] == "Acme"


def test_adzuna_country_routing_and_source_url_safety():
    from src.tools.job_postings import normalize_postings

    assert JobPostingsTool._country_for_location("Austin, Texas") == "us"
    assert JobPostingsTool._country_for_location("Bangalore") == "in"
    assert JobPostingsTool._country_for_location("Berlin") == "de"
    result = normalize_postings([{"title": "Data Analyst", "url": "javascript:alert(1)"}])
    assert result[0]["url"] is None
    tracked = normalize_postings([{
        "title": "Data Analyst", "url": "https://jobs.example/1?utm_source=private-app-id&v=1"
    }])
    assert tracked[0]["url"] == "https://jobs.example/1?v=1"


def test_job_search_is_a_langchain_tool(monkeypatch):
    async def fake_fetch(self, query, location, lookback_days=30):
        return []

    monkeypatch.setattr(JobPostingsTool, "fetch_live", fake_fetch)
    result = asyncio.run(search_job_postings.ainvoke({"query": "Engineer", "location": "Texas"}))
    assert result == []
    assert search_job_postings.name == "search_job_postings"


def test_model_tool_calling_path_uses_bound_jobs_tool(monkeypatch):
    calls = []

    async def fake_fetch(self, query, location, lookback_days=30):
        calls.append((query, location))
        return []

    monkeypatch.setattr(JobPostingsTool, "fetch_live", fake_fetch)
    class FakeResponse:
        tool_calls = [
            {
                "name": "search_job_postings",
                "args": {"query": "Engineer", "location": "Texas"},
            },
            {
                "name": "search_job_postings",
                "args": {"query": "Engineer", "location": "Texas"},
            },
        ]

    class FakeModel:
        def bind_tools(self, tools, tool_choice):
            assert tools[0].name == "search_job_postings"
            assert tool_choice == "required"
            return self

        async def ainvoke(self, messages):
            return FakeResponse()

    result = asyncio.run(
        search_postings_with_model("Engineer", "Texas", model=FakeModel())
    )
    assert result == []
    assert len(calls) == 1


def test_model_cannot_redirect_jobs_tool(monkeypatch):
    calls = []

    async def fake_fetch(self, query, location, lookback_days=30):
        calls.append(1)
        return []

    monkeypatch.setattr(JobPostingsTool, "fetch_live", fake_fetch)

    class FakeModel:
        def bind_tools(self, tools, tool_choice):
            return self

        async def ainvoke(self, messages):
            return type("Reply", (), {"tool_calls": [{
                "name": "search_job_postings",
                "args": {"query": "Other role", "location": "London"},
            }]})()

    import pytest

    with pytest.raises(ValueError, match="approved job query"):
        asyncio.run(search_postings_with_model("Analyst", "London", model=FakeModel()))
    assert calls == []


def test_adzuna_query_uses_broadened_window(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    seen = {}

    async def fake_get(self, url, params):
        seen.update(params)
        return httpx.Response(
            200,
            json={"results": [{"title": "Analyst", "redirect_url": "https://example.test/1"}]},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    result = asyncio.run(JobPostingsTool().fetch_live("Analyst", "London", 90))
    assert seen["max_days_old"] == 90
    assert seen["what"] == "Analyst"
    assert result[0]["title"] == "Analyst"
