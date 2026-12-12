

import uuid
from contextlib import contextmanager
import time


@contextmanager
def trace_span(span_name: str):
    trace_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()
    try:
        yield trace_id
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000
        print(f"[TRACE {trace_id}] {span_name} completed in {elapsed_ms:.2f}ms")
