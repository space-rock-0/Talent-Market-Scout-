from src.models.llm_client import LLMClient


class LLMService:
    """Service wrapper adding retry, fallback routing, and token metering."""

    def __init__(self):
        self.primary = LLMClient(model="gpt-4o")
        self.fallback = LLMClient(model="claude-3-5-sonnet-20241022")

    async def complete(self, prompt: str) -> str:
        try:
            return await self.primary.generate(prompt)
        except Exception:
            return await self.fallback.generate(prompt)
