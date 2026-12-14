# Talent Market Scout Agent

The scout accepts a hiring role and location, pauses for clarification when needed, gathers public job postings, and produces a Pydantic-validated JSON and Markdown market brief. A LangGraph `StateGraph` routes clarification, optional plan approval, capped search retries, and parallel 50-posting analysis batches. Groq selects the bound LangChain jobs tool and reviews posting batches; deterministic calculations and a marked fallback protect the brief when model output fails.

## Run the scout on Windows

From the project root with uv installed, run:

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements-scout.txt
.\.venv\Scripts\python.exe -m uvicorn src.api.routes:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs and try `POST /scout/intake` with `{"role":"Data Analyst","location":"Berlin","currency":"EUR"}`. Try `{"role":"Engineer","location":"Texas"}` to see the clarification branch. Intake uses simple rules and currently accepts structured fields. Both branches finish after returning their intake result. No API credentials are needed.

Open `http://127.0.0.1:8000/scout` for the local web form. It handles clarification, optional plan approval, currency preferences, and JSON/Markdown downloads. Check the live-source box deliberately: each run can spend an Adzuna hit. Offline runs with supplied postings are available through the API.

The full pipeline is available at `POST /scout/run`. It pauses ambiguous requests and returns 1–3 questions with a `thread_id`; resume that run with `POST /scout/run/{thread_id}/resume` and `{"answers":[...]}`. Set `approve_plan: true` for an optional second pause and resume with `{"approve":true,"plan_updates":{"location":"Manchester"}}`. Clear requests return a structured JSON brief plus Markdown. For offline runs, pass normalized or raw postings in `postings`. Set `live_source: true` to fetch a live source. SQLite checkpoints preserve paused threads across restarts. Pass a stable `user_id` to remember currency via a LangGraph SQLite Store.

Live API runs default to `live_max_searches: 3`: the initial search and up to two broadened retries if the plan's target is not met. Each attempt can spend an Adzuna hit. The sample generator uses one attempt for the clear case and up to three for the ambiguous case. The LLM chooses title and location variants, a date window, and a bounded target of at most 50 postings; the graph decides when to retry.

## Configure live providers

Copy `.env.example` to `.env` and set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ADZUNA_COUNTRY` (two-letter country code), and `ADZUNA_CURRENCY`. Register for the credentials on the Adzuna developer site. Create a Groq API key at `https://console.groq.com/keys` and set `GROQ_API_KEY`; the default `GROQ_MODEL` is `openai/gpt-oss-20b`. The project uses Groq's OpenAI-compatible API endpoint through LangChain's client library; it does not require an OpenAI API key. Keep `.env` local; it is gitignored. Check your Groq account's free-plan rate limits before live runs. Without Adzuna credentials, `live_source: true` uses Arbeitnow, which has limited regional coverage. See [docs/job_sources.md](docs/job_sources.md) for provider routing and API-use guardrails. Adzuna and Arbeitnow run concurrently; Remotive is added only for explicit remote searches.

The local Adzuna quota guard defaults to 4 hits/minute and 20 hits/day and rolling 31 days, below the stated account limits. It records attempted hits in `data/adzuna_quota.sqlite` and cannot know calls made outside this app. The API accepts `SCOUT_API_TOKEN` in `.env`; when set, POST scout routes require the `X-Scout-Token` header. Use HTTPS and a unique secret for any deployment.

Two real source-backed runs are in [`samples/clear`](samples/clear) and [`samples/ambiguous`](samples/ambiguous): Data Analyst in Bangalore (51 postings) and Engineer in Texas, clarified to software Engineer in Austin (15 postings). Both include disclosed-pay examples, but the pay bands are provisional because only four and five ads respectively have comparable ranges. The clear sample has too few repeated skill mentions to recommend a job-description skill. Both samples record Groq rate-limit fallbacks; the numeric brief is calculated from source records. LLM batch review has a 25-second timeout and falls back to deterministic skill extraction on error. Posting volume is a demand proxy, not a measure of candidate supply. The salary analysis does not convert currencies. Arbeitnow has limited regional coverage.

See [the assessment gap audit](docs/assessment_gap_audit.md) and [one-page write-up](docs/writeup.md). The API token is a single-operator control, not per-user authentication or a production multi-tenant security system.

## Observability

The scout supports Langfuse tracing for LangGraph, Groq model calls, tool calls,
retries, batches, tokens, latency, fallback use, and custom quality scores. Add
`LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to `.env` to view traces at
<https://cloud.langfuse.com>. OpenTelemetry spans can also be exported to any
OTLP collector with `OTEL_EXPORTER_OTLP_ENDPOINT`. See
[`docs/observability.md`](docs/observability.md) for setup and the metric list.

Run checks with `.\.venv\Scripts\ruff.exe check .` and `.\.venv\Scripts\python.exe -m pytest tests evals -q`.

## Project layout and checks

- `src/workflows/scout_graph.py` defines the LangGraph state transitions and pause/resume flow.
- `src/tools/` fetches and normalizes postings; `src/core/` and `src/services/` plan searches and build the brief.
- `src/api/` serves the web UI and FastAPI routes; `guardrails/` validates input and output.
- `tests/` and `evals/` cover behavior; `samples/` contains the two submitted runs and question transcripts.
- `docs/` contains the [architecture write-up](docs/writeup.md), [demo guide](docs/demo_walkthrough.md), and [known gaps](docs/assessment_gap_audit.md).

On Windows, run `.\.venv\Scripts\ruff.exe check .` and `.\.venv\Scripts\python.exe -m pytest tests evals -q`. On a system with Make, `make lint`, `make test`, and `make eval` run the corresponding checks.

## Docker

Copy `.env.example` to `.env`, add any provider credentials you intend to use, and run `docker compose up --build`. The API is then available at `http://localhost:8000`.
