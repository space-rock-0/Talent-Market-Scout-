import json
from pathlib import Path

import pytest

GOLDEN_SET = Path(__file__).parent / "golden_set.jsonl"


@pytest.fixture(scope="session")
def golden_cases():
    """Load evals/golden_set.jsonl as a list of dicts.

    The shipped file stores entries separated by a literal backslash-n on a single
    line, so normalise that to real newlines before parsing (works for both forms).
    """
    text = GOLDEN_SET.read_text().replace("\\n", "\n")
    return [json.loads(line) for line in text.splitlines() if line.strip()]
