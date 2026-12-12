# Architecture

> Status: current implementation, including known prototype limitations.

## Layers
| Layer | Path | Role |
|---|---|---|
| Agents | `src/agents/` | think -> act -> observe loop (`BaseAgent`), plus Autonomous, Planning, Execution, Critic, Reasoning, Learning, Collaborative, Research |
| Core | `src/core/` | planner, executor, reasoning, decision maker, shared `AgentState` |
| Tools | `src/tools/` | `BaseTool`, `ToolRegistry`, web search, SQL, calculator, weather, summarize |
| Memory | `src/memory/` | short-term, long-term, conversation, checkpointer, summarizer |
| Workflows | `src/workflows/` | sequential, parallel, hybrid, routing, human approval, graph |
| Orchestrators | `src/orchestrators/` | LangGraph, CrewAI, custom |
| Protocols | `src/protocols/` | MCP, A2A, hybrid |
| Models / Services | `src/models/`, `src/services/` | LLM + embedding clients, vector store, telemetry |
| API | `src/api/` | FastAPI app (`/health`, `/chat`) |
| Safety | `guardrails/` | input checks, output checks, policies, red-team notes |
| Observability | `observability/` | tracing, cost tracker, latency |
| Quality | `tests/`, `evals/` | unit tests, golden-set evals |

## Request flow

`POST /chat` is handled by `src/api/routes.py`. FastAPI validates the body as
`ChatRequest`, then passes `request.query` to the module-level
`AutonomousAgent`. `BaseAgent.run` records the user message, calls
`AutonomousAgent.think`, then calls `act`, records the result with `observe`,
and returns it as a string. `think` first applies `check_input_safety`; blocked
queries become a guardrail message. Safe queries are sent to `Planner`, whose
current deterministic plan always contains a `web_search` step followed by a
`summarize` step. `Executor` runs those steps through `ToolRegistry`, joins
their results with ` | `, and `AutonomousAgent.act` applies
`check_output_safety` before returning the sanitized response. The route wraps
that response in `ChatResponse`, preserving `session_id` and returning the
request `mode` in `metadata`. Exceptions are converted to HTTP 500 responses.

## Infra
`docker-compose.yml` runs the API plus Postgres, Redis and Qdrant.

## Known gaps

- `WebSearchTool`, `WeatherTool`, and `SummarizeTool` return deterministic
  strings; `SQLQueryTool` validates the `SELECT` prefix but does not query a
  database. `CalculatorTool` is the only tool that performs real computation.
- The planner ignores tool configuration and always emits web search plus
  summarize, so calculator and weather requests are not routed automatically.
- The three orchestrators are available but are not wired into the `/chat`
  endpoint; the endpoint uses `AutonomousAgent` directly.
- Session IDs are echoed but no conversation memory or checkpointing is
  attached to the API request path.
- External model, vector-store, Redis, and database integrations are present
  as scaffolding rather than complete runtime dependencies.
