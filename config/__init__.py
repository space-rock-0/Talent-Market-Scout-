import yaml
from pathlib import Path
from typing import Any, Dict

CONFIG_DIR = Path(__file__).parent


def load_yaml_config(filename: str) -> Dict[str, Any]:
    path = CONFIG_DIR / filename
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
