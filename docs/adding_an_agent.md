# Adding an agent

1. Subclass `BaseAgent` in `src/agents/<name>_agent.py` (custom ones go in `src/agents/custom/`).
2. Implement `async think(observation)` and `async act(decision)`.
3. Export it from `src/agents/__init__.py`.
4. Add settings to `config/agent_config.yaml` if it needs any.
5. Add a test in `tests/test_agents.py`.
6. Run `make lint test eval`.
