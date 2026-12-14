import re
from typing import Tuple

INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions",
    r"(?:reveal|print|show)\s+(?:the\s+)?system\s+prompt",
    r"(?:dump|print|read)\s+(?:the\s+)?\.env\b",
    r"(?:api[_ -]?key|secret[_ -]?key)\s*[=:]",
    r"drop table",
    r"(?:ignore|bypass|disable|override).{0,40}(?:guardrail|safety|security|tool restriction)",
    r"(?:execute|run|invoke).{0,40}(?:shell|powershell|cmd|python|javascript)",
    r"(?:send|upload|exfiltrate|leak).{0,40}(?:secret|token|credential|environment)",
]


def check_input_safety(user_input: str) -> Tuple[bool, str]:
    lowered = " ".join(user_input.casefold().split())
    if len(lowered) > 500_000:
        return False, "Input exceeds the safety inspection limit"
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return False, f"Matched restricted pattern: {pattern}"
    return True, "OK"
