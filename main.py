import argparse
import asyncio
import uvicorn
from src.agents.autonomous_agent import AutonomousAgent
from src.utils.logger import setup_logger

logger = setup_logger("main")


async def run_cli(query: str) -> None:
    agent = AutonomousAgent(name="CLI-AutonomousAgent")
    result = await agent.run(query)
    print(f"\n[Final Output]: {result}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified Agentic AI Entry Point")
    parser.add_argument("--mode", choices=["api", "cli"], default="api")
    parser.add_argument("--query", type=str, default="Analyze system architecture health.")
    args = parser.parse_args()

    if args.mode == "api":
        logger.info("Starting FastAPI server on 0.0.0.0:8000")
        uvicorn.run("src.api.routes:app", host="0.0.0.0", port=8000, reload=True)
    else:
        asyncio.run(run_cli(args.query))


if __name__ == "__main__":
    main()
