"""Durable, metadata-only events for scout node and provider diagnostics."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any


_trace_id: ContextVar[str | None] = ContextVar("scout_trace_id", default=None)


def set_trace_id(trace_id: str) -> None:
    _trace_id.set(trace_id)


def record_event(name: str, **fields: Any) -> None:
    allowed = {"attempt", "batch", "postings", "status", "reason", "tool",
               "duration_ms", "input_tokens", "output_tokens", "retry", "score"}
    event = {"at": datetime.now(timezone.utc).isoformat(),
             "trace_id": _trace_id.get(), "event": name}
    event.update({key: value for key, value in fields.items() if key in allowed})
    try:
        directory = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "logs"
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "scout_events.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(event, default=str) + "\n")
    except OSError:
        pass
