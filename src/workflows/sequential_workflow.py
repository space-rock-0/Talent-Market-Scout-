from typing import List
from src.agents.base_agent import BaseAgent


class SequentialWorkflow:
    """Executes a pipeline of agents sequentially, passing output forward."""

    def __init__(self, agents: List[BaseAgent]):
        self.agents = agents

    async def run(self, initial_input: str) -> str:
        data = initial_input
        for agent in self.agents:
            data = await agent.run(data)
        return data
