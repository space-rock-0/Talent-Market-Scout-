---
name: run-evals
description: Run the golden-set evals and tests, then summarize failures with file and cause.
---

1. Run `make test` and `make eval`.
2. For each failure, report test name, file, and the likely cause.
3. Do not weaken or delete assertions to make evals pass; fix the code or ask.
4. Cases live in `evals/golden_set.jsonl`; keep the same keys (`id`, `query`, `expected_tool`, `expected_answer`).
