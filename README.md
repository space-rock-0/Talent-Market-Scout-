# Talent Market Scout Agent

The scout accepts a hiring role and location, pauses for clarification when needed, gathers public job postings, and produces a Pydantic-validated JSON and Markdown market brief. A LangGraph `StateGraph` routes clarification, optional plan approval, capped search retries, and parallel 50-posting analysis batches. Groq selects the bound LangChain jobs tool and reviews posting batches; deterministic calculations and a marked fallback protect the brief when model output fails.

## Run the scout on Windows

From the project root with uv installed, run:

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn src.api.routes:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs and try `POST /scout/intake` with `{"role":"Data Analyst","location":"Berlin","currency":"EUR"}`. Try `{"role":"Engineer","location":"Texas"}` to see the clarification branch. Intake uses simple rules and currently accepts structured fields. Both branches finish after returning their intake result. No API credentials are needed.

Open `http://127.0.0.1:8000/scout` for the local web form. It handles clarification, optional plan approval, currency preferences, and JSON/Markdown downloads. Check the live-source box deliberately: each run can spend an Adzuna hit. Offline runs with supplied postings are available through the API.

The full pipeline is available at `POST /scout/run`. It pauses ambiguous requests and returns 1–3 questions with a `thread_id`; resume that run with `POST /scout/run/{thread_id}/resume` and `{"answers":[...]}`. Set `approve_plan: true` for an optional second pause and resume with `{"approve":true,"plan_updates":{"location":"Manchester"}}`. Clear requests return a structured JSON brief plus Markdown. For offline runs, pass normalized or raw postings in `postings`. Set `live_source: true` to fetch a live source. SQLite checkpoints preserve paused threads across restarts. Pass a stable `user_id` to remember currency via a LangGraph SQLite Store.

Live runs default to `live_max_searches: 1` to protect low-quota Adzuna accounts. Set it to 2 or 3 only when you intentionally want broadening retries; each search attempt may spend one Adzuna API hit.

## Configure live providers

Copy `.env.example` to `.env` and set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRY` (two-letter country code), and `ADZUNA_CURRENCY`. Register for the credentials on the Adzuna developer site. Create a Groq API key at `https://console.groq.com/keys` and set `GROQ_API_KEY`; the default `GROQ_MODEL` is `openai/gpt-oss-20b`. The project uses Groq's OpenAI-compatible API endpoint through LangChain's client library; it does not require an OpenAI API key. Keep `.env` local; it is gitignored. Check your Groq account's free-plan rate limits before live runs. Without Adzuna credentials, `live_source: true` uses Arbeitnow, which has limited regional coverage.

The local Adzuna quota guard defaults to 4 hits/minute and 20 hits/day and rolling 31 days, below the stated account limits. It records attempted hits in `data/adzuna_quota.sqlite` and cannot know calls made outside this app. The API accepts `SCOUT_API_TOKEN` in `.env`; when set, POST scout routes require the `X-Scout-Token` header. Use HTTPS and a unique secret for any deployment.

Two real source-backed runs are in [`samples/clear`](samples/clear) and [`samples/ambiguous`](samples/ambiguous). Both show the salary edge case: the sampled Adzuna salaries were predicted, so disclosed-pay metrics are unavailable. The latter includes the two clarification questions and answers. Larger live posting batches can trigger Groq's free-tier output limits; a smaller-batch retry and a clearly marked deterministic fallback are used. Posting volume is a demand proxy, not a measure of candidate supply. The salary analysis does not convert currencies. Arbeitnow has limited regional coverage.

See [the assessment gap audit](docs/assessment_gap_audit.md) and [one-page write-up](docs/writeup.md). The API token is a single-operator control, not per-user authentication or a production multi-tenant security system.

Run checks with `.\.venv\Scripts\ruff.exe check .` and `.\.venv\Scripts\python.exe -m pytest tests evals -q`.

## Original template

A comprehensive, production-grade Agentic AI template merging:
1. **Multi-Paradigm Agents** (Autonomous, Learning, Reasoning, Collaborative, Planning, Execution, Critic/Monitoring, Research)
2. **Protocol & Framework Interoperability** (MCP, A2A, LangGraph, CrewAI)
3. **Production Serving & Infrastructure** (FastAPI REST API, Docker, Docker Compose for Postgres/Redis/Qdrant)
4. **Safety, Governance & FinOps** (Input/Output Guardrails, Red-Team Specs, Golden-Set Evals, Cost/Latency/Trace Observability)

## Quick Start
```bash
cp .env.example .env
pip install -r requirements.txt
python main.py --mode api
```

## Project Structure

- `src/agents/`, `src/core/`: agent contracts, planning, execution, and state.
- `src/tools/`, `src/memory/`: registered tools and memory implementations.
- `src/api/`: FastAPI routes and request/response schemas.
- `src/orchestrators/`, `src/workflows/`, `src/protocols/`: optional coordination layers.
- `guardrails/`: guardrail implementation; `src/guardrails/` re-exports it.
- `tests/`, `evals/`, `docs/`: unit tests, golden-set checks, and design notes.

## Commands

Use the Make targets for repeatable workflows:

```bash
make install       # install runtime and development dependencies
make run-api       # start FastAPI on port 8000
make run-cli Q="Summarize this architecture"
make lint          # run Ruff checks
make test          # run tests/
make eval          # run evals/
make format        # format and autofix Ruff findings
```

## Environment Variables

Copy `.env.example` to `.env`. The scout settings are `GROQ_API_KEY`,
`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRY`, and `ADZUNA_CURRENCY`.
The original template also defines `ANTHROPIC_API_KEY`, `DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `LOG_LEVEL`,
`API_HOST`, `API_PORT`, `WEB_SEARCH_API_KEY`, and `WEATHER_API_KEY`. The tool
keys are placeholders while those integrations remain stubs. Never commit
`.env` or real credentials.

## Docker

With Docker Desktop running, create `.env` and start the API plus Postgres,
Redis, and Qdrant with:

```bash
docker compose up --build
```

The API is available at `http://localhost:8000`; stop the stack with
`docker compose down`.

## Tests and Evaluations

Run `make test` for the unit suite and `make eval` for the golden-set
trajectory and answer checks. Run `make lint` before submitting changes. New
tools and user-facing behavior should include both a focused test and an
appropriate entry in `evals/golden_set.jsonl`.
