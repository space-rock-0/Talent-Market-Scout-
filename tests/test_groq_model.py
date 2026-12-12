from src.services.groq_model import groq_model


def test_groq_model_uses_groq_endpoint_without_openai_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test-only-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    model = groq_model()
    assert model.model_name == "openai/gpt-oss-20b"
    assert str(model.openai_api_base).rstrip("/") == "https://api.groq.com/openai/v1"


def test_groq_model_offline_without_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert groq_model() is None
