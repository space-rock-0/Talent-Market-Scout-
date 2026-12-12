import time
import asyncio
from src.agents.autonomous_agent import AutonomousAgent


async def benchmark():
    agent = AutonomousAgent()
    start = time.perf_counter()
    await agent.run("Benchmark latency test")
    elapsed = (time.perf_counter() - start) * 1000
    print(f"AutonomousAgent latency: {elapsed:.2f} ms")


if __name__ == "__main__":
    asyncio.run(benchmark())
