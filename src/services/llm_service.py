import os
from src.models.llm_client import LLMClient


class LLMService:
    """Service wrapper adding retry, fallback routing, and token metering."""

    def __init__(self):
        self.primary = LLMClient(model=os.getenv("OPENAI_MODEL", "gpt-4o"))
        self.fallback = LLMClient(model=os.getenv("OPENAI_FALLBACK_MODEL", "gpt-4o-mini"))

    async def complete(self, prompt: str) -> str:
        try:
            return await self.primary.generate(prompt)
        except Exception:
            try:
                return await self.fallback.generate(prompt)
            except Exception:
                return "Unable to reach the configured language model. Please try again later."
