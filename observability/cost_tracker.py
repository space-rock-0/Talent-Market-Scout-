class CostTracker:
    """Tracks token consumption and USD spend per run against FinOps budgets."""

    PRICING_PER_1K = {"gpt-4o": 0.005, "claude-3-5-sonnet": 0.003}

    def __init__(self):
        self.total_usd = 0.0

    def record(self, model: str, tokens: int) -> float:
        rate = self.PRICING_PER_1K.get(model, 0.002)
        cost = (tokens / 1000.0) * rate
        self.total_usd += cost
        return round(cost, 6)
