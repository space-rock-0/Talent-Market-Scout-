import os
from typing import Optional


class LLMClient:
    """Unified provider-agnostic LLM client interface (OpenAI, Anthropic, Groq)."""

    def __init__(self, model: str = "gpt-4o", temperature: float = 0.2):
        self.model = model
        self.temperature = temperature
        self.api_key: Optional[str] = os.getenv("OPENAI_API_KEY")

    async def generate(self, prompt: str) -> str:
        return f"[{self.model} response]: Processed '{prompt[:80]}'"
