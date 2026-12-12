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
    _started: float = field(default_factory=time.perf_counter, repr=False)

    def finish(self, status: str, postings: int = 0, analysis_batches: int = 0) -> dict[str, Any]:
        self.status = status
        self.postings = postings
        self.analysis_batches = analysis_batches
        self.duration_ms = round((time.perf_counter() - self._started) * 1000, 2)
        result = asdict(self)
        result.pop("_started", None)
        try:
            directory = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs"
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / "scout_runs.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(result) + "\n")
        except OSError:
            pass
        return result
