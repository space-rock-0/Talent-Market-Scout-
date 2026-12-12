import asyncio

from src.services.posting_analysis import BatchJudgment, assess_posting_batch


def test_structured_posting_analysis_accepts_only_grounded_skills(monkeypatch):
    class FakeStructured:
        async def ainvoke(self, messages):
            assert "SQL" in messages[1].content
            return {"postings": [{"index": 0, "skills": ["SQL", "Rust"]}],
                    "demand_note": "One ad", "compensation_note": "No pay",
                    "skills_note": "SQL"}

    class FakeModel:
        def with_structured_output(self, schema, **kwargs):
            assert schema is BatchJudgment
            assert kwargs == {"method": "json_schema", "strict": True}
            return FakeStructured()

    monkeypatch.setattr("src.services.posting_analysis.groq_model", lambda: FakeModel())
    skills, note = asyncio.run(assess_posting_batch(
        [{"title": "Data Analyst", "description": "SQL"}], "Data Analyst", "London"
    ))
    assert skills == {0: ["SQL"]}
    assert note is None
