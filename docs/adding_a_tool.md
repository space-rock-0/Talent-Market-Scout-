# Adding a tool

1. Create `src/tools/<name>.py` with a `BaseTool` subclass (`name`, `description`, `async execute`).
2. Register it in `ToolRegistry.__init__` in `src/tools/registry.py`.
3. Add the tool name to `tools.enabled` in `config/tool_config.yaml`.
4. Add a test in `tests/test_tools.py` and, if user-facing, a case in `evals/golden_set.jsonl`.
5. Run `make lint test eval`.
