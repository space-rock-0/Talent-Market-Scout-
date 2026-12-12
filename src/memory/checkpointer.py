import json
from pathlib import Path
from typing import Any, Dict


class StateCheckpointer:
    """Persists agent execution state to disk/DB so interrupted runs can resume."""

    def __init__(self, checkpoint_dir: str = "data/checkpoints"):
        self.dir = Path(checkpoint_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def save(self, run_id: str, state: Dict[str, Any]) -> None:
        path = self.dir / f"{run_id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, default=str)

    def load(self, run_id: str) -> Dict[str, Any]:
        path = self.dir / f"{run_id}.json"
        if not path.exists():
            return {}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
