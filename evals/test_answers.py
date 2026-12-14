import asyncio
import json
from pathlib import Path

import pytest
import httpx

from src.tools.calculator import CalculatorTool
from src.tools.registry import ToolRegistry


def test_calculator_grounded_answer():
    calc = CalculatorTool()
    res = asyncio.run(calc.execute("25 * 48"))
    assert res == "1200"


def test_golden_set_is_one_json_object_per_line():
    golden_path = Path(__file__).with_name("golden_set.jsonl")
    lines = golden_path.read_text(encoding="utf-8").splitlines()
    required_keys = {"id", "query", "expected_tool", "expected_answer"}
    cases = [json.loads(line) for line in lines]
    assert len(lines) == len(cases)
    assert all(set(case) == required_keys for case in cases)
    assert {case["expected_tool"] for case in cases} >= {
        "calculator",
        "weather",
        "summarize",
    }


@pytest.mark.parametrize("case_index", range(7))
def test_golden_case_executes_expected_tool(golden_cases, case_index, monkeypatch):
    case = golden_cases[case_index]
    tool = case["expected_tool"]
    query = case["query"]
    if tool == "calculator":
        payload = query.removeprefix("Calculate ")
    elif tool == "weather":
        payload = query.removeprefix("Weather in ")
        async def weather_response(self, url, **kwargs):
            data = ({"results": [{"name": payload, "country": "India",
                                  "latitude": 18.52, "longitude": 73.85}]}
                    if "geocoding" in url else
                    {"current": {"temperature_2m": 25, "wind_speed_10m": 4,
                                 "weather_code": 0}})
            return httpx.Response(200, json=data, request=httpx.Request("GET", url))
        monkeypatch.setattr(httpx.AsyncClient, "get", weather_response)
    elif tool == "summarize":
        payload = query.removeprefix("Summarize ")
    elif tool == "public_job_sources":
        payload = {}
    else:
        payload = [
            {"title": "Analyst", "url": "https://example.test/1"},
            {"title": "Analyst", "url": "https://example.test/1"},
        ]
    result = asyncio.run(ToolRegistry().invoke(tool, payload))
    if tool == "job_postings":
        assert len(result) == 1
    else:
        assert case["expected_answer"].casefold() in str(result).casefold()
