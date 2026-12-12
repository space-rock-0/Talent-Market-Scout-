import asyncio
from src.core.planner import Planner


def test_planner_trajectory():
    planner = Planner()
    plan = asyncio.run(planner.create_plan("Compare Q3 cloud spend"))
    assert len(plan) >= 2
    assert plan[0]["tool"] == "web_search"
