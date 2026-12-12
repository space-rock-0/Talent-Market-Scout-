import asyncio
from typing import List
from src.agents.base_agent import BaseAgent


class ParallelWorkflow:
    """Fans out the same task across multiple agents concurrently."""

    def __init__(self, agents: List[BaseAgent]):
        self.agents = agents

    async def run(self, shared_input: str) -> List[str]:
        tasks = [agent.run(shared_input) for agent in self.agents]
        return await asyncio.gather(*tasks)
