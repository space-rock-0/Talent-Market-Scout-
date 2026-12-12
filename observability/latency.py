import time


class LatencyMonitor:
    def __init__(self):
        self.timings = {}

    def record(self, step_name: str, duration_ms: float) -> None:
        self.timings.setdefault(step_name, []).append(duration_ms)
