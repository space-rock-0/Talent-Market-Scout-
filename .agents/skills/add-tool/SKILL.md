---
name: add-tool
description: Add a new tool to src/tools, register it in ToolRegistry, enable it in tool_config.yaml, and cover it with a test and eval case.
---

1. Create `src/tools/<name>.py` subclassing `BaseTool` with `name`, `description`, `async execute`.
2. Register it in `ToolRegistry.__init__` (`src/tools/registry.py`).
3. Add the name under `tools.enabled` in `config/tool_config.yaml`.
4. Add a test in `tests/test_tools.py`; add a case to `evals/golden_set.jsonl` if user-facing.
5. Run `make lint test eval`.
