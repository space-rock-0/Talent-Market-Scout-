import pytest


@pytest.fixture(autouse=True)
def _dummy_env(monkeypatch):
    """Keep tests offline: dummy keys so no code path needs real credentials."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")


@pytest.fixture
def sample_query() -> str:
    return "Summarize latest AI architecture trends"
