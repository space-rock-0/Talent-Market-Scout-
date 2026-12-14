"""Small, dependency-free telemetry records for scout API runs."""

import time
import uuid
import json
import os
from pathlib import Path
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ScoutRunMetrics:
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    status: str = "running"
    duration_ms: float = 0.0
    postings: int = 0
    analysis_batches: int = 0
    llm_calls: int = 0
    llm_successes: int = 0
    llm_failures: int = 0
    llm_retries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    tool_successes: int = 0
    tool_failures: int = 0
    tool_retries: int = 0
    search_retries: int = 0
    postings_fetched: int = 0
    postings_accepted: int = 0
    postings_deduplicated: int = 0
    search_attempts: int = 0
    fallbacks: int = 0
    spans: dict[str, list[float]] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    score_comments: dict[str, str] = field(default_factory=dict)
    _started: float = field(default_factory=time.perf_counter, repr=False)

    def record_llm_call(self) -> None:
        self.llm_calls += 1

    def record_llm_success(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.llm_successes += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    def record_llm_failure(self, error_type: str = "unknown") -> None:
        self.llm_failures += 1

    def record_llm_retry(self) -> None:
        self.llm_retries += 1

    def record_tool_call(self, name: str = "unknown") -> None:
        self.tool_calls += 1

    def record_tool_success(self, output: Any = None) -> None:
        self.tool_successes += 1

    def record_tool_failure(self, error_type: str = "unknown") -> None:
        self.tool_failures += 1

    def record_tool_retry(self) -> None:
        self.tool_retries += 1

    def record_search_attempt(self, retry: bool = False) -> None:
        self.search_attempts += 1
        if retry:
            self.search_retries += 1

    def record_postings(self, fetched: int = 0, accepted: int = 0, deduplicated: int = 0) -> None:
        self.postings_fetched += max(fetched, 0)
        self.postings_accepted += max(accepted, 0)
        self.postings_deduplicated += max(deduplicated, 0)

    def record_span(self, name: str, duration_ms: float) -> None:
        self.spans.setdefault(name, []).append(round(duration_ms, 2))

    def record_score(self, name: str, value: float, comment: str | None = None) -> None:
        self.scores[name] = round(float(value), 6)
        if comment:
            self.score_comments[name] = comment

    def finish(self, status: str, postings: int = 0, analysis_batches: int = 0) -> dict[str, Any]:
        self.status = status
        self.postings = postings
        self.analysis_batches = analysis_batches
        self.duration_ms = round((time.perf_counter() - self._started) * 1000, 2)
        result = asdict(self)
        result.pop("_started", None)
        result["total_tokens"] = self.input_tokens + self.output_tokens
        result["llm_success_rate"] = round(
            self.llm_successes / self.llm_calls, 4
        ) if self.llm_calls else None
        result["tool_success_rate"] = round(
            self.tool_successes / self.tool_calls, 4
        ) if self.tool_calls else None
        try:
            directory = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs"
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / "scout_runs.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(result) + "\n")
        except OSError:
            pass
        if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
            try:
                from langfuse import get_client
                get_client().flush()
            except Exception:
                pass
        return result
