# Unified Agentic AI Project — Codex instructions

Production-style agentic AI template: multi-paradigm agents, MCP/A2A protocols, LangGraph/CrewAI
orchestration, FastAPI serving, guardrails, evals, observability.

## Layout
- `src/agents/` agents (all extend `BaseAgent`: think -> act -> observe)
- `src/core/` planner, executor, reasoning, state
- `src/tools/` tools + `registry.py` (`ToolRegistry`)
- `src/workflows/`, `src/orchestrators/`, `src/protocols/`, `src/memory/`
- `src/api/` FastAPI app; `main.py` is the entry point
- `guardrails/` real implementation; `src/guardrails/` is a re-export shim
- `config/*.yaml`, `prompts/`, `observability/`
- `tests/` unit tests, `evals/` golden-set evals, `docs/` architecture + ADRs

## Commands
- Install: `make install`
- Run API: `make run-api` (or `python main.py --mode api`)
- Tests: `make test`   Evals: `make eval`   Lint: `make lint`   Format: `make format`

## Conventions
- Python 3.11+, type hints, `async def` for agent/tool methods.
- Imports are absolute from the project root: `from src.tools.base_tool import BaseTool`.
- Keep code in `src/`; no secrets in code. Use `.env` (see `.env.example`).
- Every new agent/tool needs a test; user-facing behaviour needs an eval case.

## Do not
- Edit `prompts/` or `guardrails/policies.yaml` without adding a note to `prompts/CHANGELOG.md` / `guardrails/red_team.md`.
- Commit `.env`, API keys, or files under `data/logs/`.
- Delete or rename existing files unless the task says so.

## Definition of done
`make lint`, `make test` and `make eval` all pass.

## Skills
Project skills live in `.agents/skills/`: `add-agent`, `add-tool`, `run-evals`.
