---
name: add-agent
description: Add a new agent to src/agents following the BaseAgent think/act/observe contract, with export, config and test.
---

1. Create `src/agents/<name>_agent.py` (or `src/agents/custom/`) subclassing `BaseAgent`.
2. Implement `async think(observation)` returning a dict and `async act(decision)`.
3. Export it in `src/agents/__init__.py`.
4. Add config to `config/agent_config.yaml` if needed.
5. Add a test to `tests/test_agents.py`.
6. Run `make lint test eval`.
