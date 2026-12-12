from typing import Dict, Any, List


def validate_required_keys(payload: Dict[str, Any], required: List[str]) -> bool:
    return all(key in payload and payload[key] is not None for key in required)
