"""Groq chat model via its OpenAI-compatible endpoint."""

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


def groq_model() -> ChatOpenAI | None:
    load_dotenv()
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return None
    return ChatOpenAI(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        api_key=key,
        base_url="https://api.groq.com/openai/v1",
        temperature=0,
        max_retries=1,
    )
