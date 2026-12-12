from typing import List, Dict


class MemorySummarizer:
    """Compresses older conversation turns to stay within token budgets."""

    def summarize_turns(self, turns: List[Dict[str, str]]) -> str:
        if not turns:
            return ""
        return f"Summary of {len(turns)} turns: " + " -> ".join(
            f"{t['role']}: {t['content'][:40]}" for t in turns
        )
