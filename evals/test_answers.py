import asyncio
import json
from pathlib import Path

import pytest

from src.tools.calculator import CalculatorTool
from src.tools.registry import ToolRegistry


def test_calculator_grounded_answer():
    calc = CalculatorTool()
    res = asyncio.run(calc.execute("25 * 48"))
    assert res == "1200"


def test_golden_set_is_one_json_object_per_line():
    golden_path = Path(__file__).with_name("golden_set.jsonl")
    lines = golden_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 6

    required_keys = {"id", "query", "expected_tool", "expected_answer"}
    cases = [json.loads(line) for line in lines]
    assert all(set(case) == required_keys for case in cases)
    assert {case["expected_tool"] for case in cases} >= {
        "calculator",
        "weather",
        "summarize",
    }


@pytest.mark.parametrize("case_index", range(6))
def test_golden_case_executes_expected_tool(golden_cases, case_index):
    case = golden_cases[case_index]
    tool = case["expected_tool"]
    query = case["query"]
    if tool == "calculator":
        payload = query.removeprefix("Calculate ")
    elif tool == "weather":
        payload = query.removeprefix("Weather in ")
    elif tool == "summarize":
        payload = query.removeprefix("Summarize ")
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
