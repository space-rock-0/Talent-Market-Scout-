# Contributing

```bash
make install        # dependencies + dev tools
pre-commit install  # optional: lint on commit
make lint test eval # must pass before a PR
```

- New agent: see `docs/adding_an_agent.md`
- New tool: see `docs/adding_a_tool.md`
- Changed a prompt: add a line to `prompts/CHANGELOG.md`
- Changed a guardrail: update `guardrails/red_team.md`
