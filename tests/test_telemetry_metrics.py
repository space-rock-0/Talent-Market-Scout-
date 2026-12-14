from observability.scout_metrics import ScoutRunMetrics


def test_run_metrics_track_calls_tokens_retries_quality_and_success_rates(tmp_path, monkeypatch):
    monkeypatch.setenv("SCOUT_DATA_DIR", str(tmp_path))
    metrics = ScoutRunMetrics()
    metrics.record_llm_call()
    metrics.record_llm_success(input_tokens=120, output_tokens=30)
    metrics.record_llm_call()
    metrics.record_llm_failure("RateLimitError")
    metrics.record_llm_retry()
    metrics.record_tool_call("search_job_postings")
    metrics.record_tool_success([{"title": "Data Analyst"}])
    metrics.record_postings(fetched=3, accepted=1, deduplicated=2)
    metrics.record_score("brief.groundedness", 0.9)

    result = metrics.finish("complete", postings=1, analysis_batches=1)

    assert result["total_tokens"] == 150
    assert result["llm_success_rate"] == 0.5
    assert result["tool_success_rate"] == 1.0
    assert result["llm_retries"] == 1
    assert result["postings_fetched"] == 3
    assert result["postings_deduplicated"] == 2
    assert result["scores"]["brief.groundedness"] == 0.9
