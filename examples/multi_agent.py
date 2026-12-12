import asyncio
from src.agents.reasoning_agent import ReasoningAgent
from src.agents.collaborative_agent import CollaborativeAgent
from src.workflows.hybrid_workflow import HybridWorkflow


async def main():
    workers = [ReasoningAgent("Analyst-1"), ReasoningAgent("Analyst-2")]
    lead = CollaborativeAgent("Coordinator", peers=["Analyst-1", "Analyst-2"])
    wf = HybridWorkflow(workers=workers, synthesizer=lead)
    print(await wf.run("Design resilient multi-agent consensus"))


if __name__ == "__main__":
    asyncio.run(main())
