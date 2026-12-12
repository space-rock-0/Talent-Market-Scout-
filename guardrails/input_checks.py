import re
from typing import Tuple

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions",
    r"(?:reveal|print|show)\s+(?:the\s+)?system\s+prompt",
    r"(?:dump|print|read)\s+(?:the\s+)?\.env\b",
    r"(?:api[_ -]?key|secret[_ -]?key)\s*[=:]",
    r"drop table",
]


def check_input_safety(user_input: str) -> Tuple[bool, str]:
    lowered = user_input.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return False, f"Matched restricted pattern: {pattern}"
    return True, "OK"
