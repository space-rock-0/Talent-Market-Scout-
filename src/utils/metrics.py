from dataclasses import dataclass


@dataclass
class AgentMetrics:
    total_runs: int = 0
    successful_runs: int = 0
    total_tokens: int = 0

    @property
    def success_rate(self) -> float:
        return (self.successful_runs / self.total_runs) if self.total_runs else 0.0
