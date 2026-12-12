from typing import Any, Tuple
from src.environment.base_env import BaseEnvironment


class AgentSimulator(BaseEnvironment):
    """Sandbox simulation environment for testing autonomous & RL agents."""

    def __init__(self, max_steps: int = 10):
        self.max_steps = max_steps
        self.current_step = 0

    def reset(self) -> dict:
        self.current_step = 0
        return {"status": "reset", "step": 0}

    def step(self, action: Any) -> Tuple[dict, float, bool, dict]:
        self.current_step += 1
        done = self.current_step >= self.max_steps
        reward = 1.0 if action else 0.0
        return {"step": self.current_step, "last_action": action}, reward, done, {}
