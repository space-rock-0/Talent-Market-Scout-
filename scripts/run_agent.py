import asyncio
from src.orchestrators.custom_orchestrator import CustomOrchestrator


async def main():
    orchestrator = CustomOrchestrator()
    result = await orchestrator.orchestrate("Evaluate multi-agent protocol routing")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
