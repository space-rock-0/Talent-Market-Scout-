import asyncio
import httpx
import pytest
import sqlite3
from src.tools.base_tool import BaseTool
from src.tools.calculator import CalculatorTool
from src.tools.registry import ToolRegistry
from src.tools.sql_query import SQLQueryTool
from src.tools.weather import WeatherTool
from src.tools.web_search import WebSearchTool
from src.tools.function_tools.summarize_tool import SummarizeTool
from src.tools.job_postings import JobPostingsTool, search_job_postings
from src.tools.public_job_sources import PublicJobSourcesTool, fetch_usajobs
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
        PublicJobSourcesTool(),
    ]
    assert all(isinstance(tool, BaseTool) for tool in tools)
    assert {tool.schema()["name"] for tool in tools} == {
        "calculator",
        "sql_query",
        "weather",
        "web_search",
        "summarize",
        "job_postings",
        "public_job_sources",
    }
    assert "WEB_SEARCH_API_KEY" in asyncio.run(WebSearchTool().execute(sample_query))
    assert asyncio.run(SummarizeTool().execute(sample_query)) == (
        f"[Summary] {sample_query}"
    )


def test_sql_tool_blocks_non_select_queries():
    result = asyncio.run(SQLQueryTool().execute("DELETE FROM candidates"))
    assert result == "Blocked: Only SELECT queries are permitted."


def test_weather_tool_rejects_missing_city_without_fake_data():
    result = asyncio.run(WeatherTool().execute(""))
    assert result == "[Weather Error] A city is required."


def test_sql_tool_executes_read_only_sqlite_query(tmp_path, monkeypatch):
    database = tmp_path / "analytics.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE metrics (name TEXT, value INTEGER)")
        connection.execute("INSERT INTO metrics VALUES ('runs', 3)")
        connection.commit()
    monkeypatch.setenv("SCOUT_SQLITE_PATH", str(database))

    result = asyncio.run(SQLQueryTool().execute("SELECT name, value FROM metrics"))

    assert '"row_count": 1' in result
    assert '"runs"' in result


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


def test_normalize_postings_deduplicates_tracking_urls_and_provider_copies():
    from src.tools.job_postings import normalize_postings

    postings = [
        {"title": "Data Analyst", "company": "Acme", "location": "Berlin",
         "url": "HTTPS://Jobs.Example/role/1/?utm_source=feed",
         "description": "Analyze product performance using SQL and Python across business teams."},
        {"title": " Data   Analyst ", "company": " acme ", "location": " Berlin ",
         "url": "https://jobs.example/role/1/",
         "description": "Analyze product performance using SQL and Python across business teams."},
        {"title": "Data Analyst", "company": "Acme", "location": "Berlin",
         "url": "https://other-feed.example/copy",
         "description": "Analyze product performance using SQL and Python across business teams."},
    ]

    result = normalize_postings(postings)

    assert len(result) == 2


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


def test_model_failure_falls_back_to_direct_jobs_source(monkeypatch):
    async def fake_fetch(self, query, location, lookback_days=30):
        return [{"title": "Engineer", "location": location}]

    monkeypatch.setattr(JobPostingsTool, "fetch_live", fake_fetch)

    class FailingModel:
        def bind_tools(self, tools, tool_choice):
            return self

        async def ainvoke(self, messages):
            raise RuntimeError("provider unavailable")

    result = asyncio.run(
        search_postings_with_model("Engineer", "London", model=FailingModel())
    )
    assert result[0]["title"] == "Engineer"


def test_model_cannot_redirect_jobs_tool_falls_back_safely(monkeypatch):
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

    result = asyncio.run(search_postings_with_model("Analyst", "London", model=FakeModel()))
    assert result == []
    assert calls == [1]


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
    assert seen["where"] == "London"
    assert result[0]["title"] == "Analyst"


def test_adzuna_normalizes_country_location(monkeypatch):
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
    asyncio.run(JobPostingsTool().fetch_live("Data Analyst", "United Kingdom", 90))

    assert seen["where"] == "UK"


def test_adzuna_uk_city_retains_country_evidence(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")

    async def fake_get(self, url, params):
        return httpx.Response(200, json={"results": [{
            "title": "Data Analyst", "location": {"display_name": "London"},
            "redirect_url": "https://example.test/analyst",
        }]}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    result = asyncio.run(JobPostingsTool()._fetch_adzuna("Data Analyst", "UK", 30))
    assert result[0]["location"] == "London, UK"


def test_adzuna_connection_failure_falls_back_to_arbeitnow(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")

    async def failed_adzuna(self, query, location, lookback_days):
        raise httpx.ConnectError("network unavailable")

    async def fallback(self, query, location):
        return [{"title": "AI Engineer", "location": location}]

    monkeypatch.setattr(JobPostingsTool, "_fetch_adzuna", failed_adzuna)
    monkeypatch.setattr(JobPostingsTool, "_fetch_arbeitnow", fallback)
    result = asyncio.run(JobPostingsTool().fetch_live("AI Engineer", "London"))
    assert result[0]["title"] == "AI Engineer"


def test_adzuna_quota_is_per_credential(monkeypatch, tmp_path):
    from src.tools.adzuna_quota import reserve_adzuna_hit

    monkeypatch.setenv("SCOUT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SCOUT_ADZUNA_MINUTE_LIMIT", "1")
    monkeypatch.setenv("SCOUT_ADZUNA_DAY_LIMIT", "1")
    monkeypatch.setenv("SCOUT_ADZUNA_MONTH_LIMIT", "1")
    monkeypatch.setenv("ADZUNA_APP_ID", "same-app")
    monkeypatch.setenv("ADZUNA_APP_KEY", "first-key")
    reserve_adzuna_hit()
    with pytest.raises(RuntimeError, match="quota guard"):
        reserve_adzuna_hit()
    monkeypatch.setenv("ADZUNA_APP_KEY", "second-key")
    reserve_adzuna_hit()


def test_provider_failures_identify_source_without_secret(monkeypatch):
    monkeypatch.setattr("src.tools.job_postings.load_dotenv", lambda: None)
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    monkeypatch.delenv("JOOBLE_API_KEY", raising=False)
    monkeypatch.delenv("USAJOBS_API_KEY", raising=False)

    async def failed(self, query, location):
        raise RuntimeError("Jobs API request failed: TimeoutException")

    monkeypatch.setattr(JobPostingsTool, "_fetch_arbeitnow", failed)
    with pytest.raises(RuntimeError, match="Arbeitnow: RuntimeError"):
        asyncio.run(JobPostingsTool().fetch_live("AI Engineer", "London"))


def test_public_sources_only_adds_remotive_for_remote(monkeypatch):
    async def arbeitnow(query, location):
        return [{"title": query, "source": "arbeitnow"}]

    async def remotive(query, location):
        return [{"title": query, "source": "remotive"}]

    monkeypatch.setattr("src.tools.public_job_sources.fetch_arbeitnow", arbeitnow)
    monkeypatch.setattr("src.tools.public_job_sources.fetch_remotive", remotive)
    local = asyncio.run(PublicJobSourcesTool().execute({
        "query": "Engineer", "location": "London", "work_mode": "hybrid",
    }))
    remote = asyncio.run(PublicJobSourcesTool().execute({
        "query": "Engineer", "location": "Remote", "work_mode": "remote",
    }))
    assert [item["source"] for item in local] == ["arbeitnow"]
    assert {item["source"] for item in remote} == {"arbeitnow", "remotive"}


def test_public_sources_adds_jsearch_and_configured_ats_in_parallel(monkeypatch):
    async def source(name, *args):
        return [{"title": name, "source": name}]

    monkeypatch.setenv("JSEARCH_API_KEY", "test-key")
    monkeypatch.setenv("GREENHOUSE_BOARDS", "acme")
    monkeypatch.setenv("LEVER_BOARDS", "acme")
    monkeypatch.setenv("ASHBY_BOARDS", "acme")
    monkeypatch.setattr("src.tools.public_job_sources.fetch_arbeitnow", lambda *a: source("arbeitnow", *a))
    monkeypatch.setattr("src.tools.public_job_sources.fetch_jsearch", lambda *a: source("jsearch", *a))
    monkeypatch.setattr("src.tools.public_job_sources.fetch_greenhouse", lambda *a: source("greenhouse", *a))
    monkeypatch.setattr("src.tools.public_job_sources.fetch_lever", lambda *a: source("lever", *a))
    monkeypatch.setattr("src.tools.public_job_sources.fetch_ashby", lambda *a: source("ashby", *a))

    result = asyncio.run(PublicJobSourcesTool().execute({
        "query": "Engineer", "location": "London", "work_mode": "hybrid",
    }))

    assert {item["source"] for item in result} == {
        "arbeitnow", "jsearch", "greenhouse", "lever", "ashby",
    }


def test_usajobs_requires_us_location_and_credentials(monkeypatch):
    monkeypatch.delenv("USAJOBS_API_KEY", raising=False)
    monkeypatch.delenv("USAJOBS_USER_AGENT", raising=False)
    assert asyncio.run(fetch_usajobs("Engineer", "London")) == []


def test_usajobs_normalizes_documented_response(monkeypatch):
    monkeypatch.setenv("USAJOBS_API_KEY", "test-key")
    monkeypatch.setenv("USAJOBS_USER_AGENT", "test@example.com")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"SearchResult": {"SearchResultItems": [{
                "MatchedObjectDescriptor": {
                    "PositionTitle": "Software Engineer",
                    "OrganizationName": "Agency",
                    "PositionLocation": [{"LocationName": "Austin, Texas"}],
                    "PositionURI": "https://jobs.example/1",
                    "UserArea": {"Details": {"JobSummary": "Build systems"}},
                }
            }]}}

    async def fake_get(self, *args, **kwargs):
        return Response()

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    result = asyncio.run(fetch_usajobs("Engineer", "Austin, Texas"))
    assert result[0]["source"] == "usajobs"
    assert result[0]["title"] == "Software Engineer"


def test_usajobs_canonicalizes_known_ai_title_typo(monkeypatch):
    monkeypatch.setenv("USAJOBS_API_KEY", "test-key")
    monkeypatch.setenv("USAJOBS_USER_AGENT", "test@example.com")

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"SearchResult": {"SearchResultItems": [{
                "MatchedObjectDescriptor": {
                    "PositionTitle": "Principal Al Software Engineer",
                    "PositionURI": "https://jobs.example/ai",
                }
            }]}}

    async def fake_get(self, url, **kwargs):
        return Response()

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    result = asyncio.run(fetch_usajobs("AI Engineer", "US"))
    assert result[0]["title"] == "Principal AI Software Engineer"
