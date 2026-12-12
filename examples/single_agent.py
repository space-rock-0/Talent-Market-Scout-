import asyncio
from src.agents.autonomous_agent import AutonomousAgent


async def main():
    agent = AutonomousAgent()
    print(await agent.run("What are the key layers of an agentic system?"))


if __name__ == "__main__":
    asyncio.run(main())
