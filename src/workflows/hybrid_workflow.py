from typing import List
from src.agents.base_agent import BaseAgent
from src.workflows.parallel_workflow import ParallelWorkflow


class HybridWorkflow:
    """Runs parallel specialist workers followed by a final synthesizer agent."""

    def __init__(self, workers: List[BaseAgent], synthesizer: BaseAgent):
        self.parallel = ParallelWorkflow(workers)
        self.synthesizer = synthesizer

    async def run(self, query: str) -> str:
        worker_outputs = await self.parallel.run(query)
        combined = "\n".join(worker_outputs)
        return await self.synthesizer.run(combined)
