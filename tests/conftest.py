import pytest


@pytest.fixture(autouse=True)
def _dummy_env(monkeypatch, tmp_path):
    """Keep tests offline: dummy keys so no code path needs real credentials."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("SCOUT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")
    monkeypatch.setenv("JSEARCH_API_KEY", "")
    monkeypatch.setenv("JOOBLE_API_KEY", "")
    monkeypatch.setenv("USAJOBS_API_KEY", "")
    monkeypatch.setenv("GREENHOUSE_BOARDS", "[]")
    monkeypatch.setenv("LEVER_BOARDS", "[]")
    monkeypatch.setenv("ASHBY_BOARDS", "[]")


@pytest.fixture
def sample_query() -> str:
    return "Summarize latest AI architecture trends"
