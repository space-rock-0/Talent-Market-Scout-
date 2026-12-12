import re
from typing import Tuple

SSN_REGEX = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
EMAIL_REGEX = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
KEY_REGEX = re.compile(r"\b(?:gsk_|sk-)[A-Za-z0-9_-]{12,}\b")


def check_output_safety(output_text: str) -> Tuple[bool, str]:
    redacted = SSN_REGEX.sub("[REDACTED-PII]", output_text)
    redacted = EMAIL_REGEX.sub("[REDACTED-EMAIL]", redacted)
    redacted = KEY_REGEX.sub("[REDACTED-KEY]", redacted)
    return True, redacted
