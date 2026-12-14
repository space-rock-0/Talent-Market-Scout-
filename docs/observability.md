# Observability

The scout emits local JSONL telemetry and can send LangGraph, LangChain, Groq,
tool, retry, token, latency, and quality telemetry to Langfuse. OpenTelemetry
spans are exported when an OTLP collector endpoint is configured.

## Langfuse dashboard

Create a project at <https://cloud.langfuse.com>, then add the project keys to
`.env`:

```env
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Restart the API and open the project dashboard. The graph run is traced with
child observations for model calls, tools, retries, batches, and brief writing.
The Langfuse callback is enabled only when both keys are present, so local
offline runs do not require an account.

## OpenTelemetry

To export spans to an OpenTelemetry collector, set:

```env
OTEL_SERVICE_NAME=talent-market-scout
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318/v1/traces
```

OpenTelemetry is the transport and standard span format. Langfuse is the
primary dashboard for this project. A collector can forward the same spans to
Tempo, Jaeger, or another compatible backend.

## Metrics captured

Each API run records LLM calls, successful and failed LLM calls, retries,
input/output/total tokens, tool calls, tool failures, fallback use, postings
fetched/accepted/deduplicated, search attempts, analysis batches, span
durations, and quality scores. The API includes these values under the
`observability` field and local records are written to:

```text
data/logs/scout_runs.jsonl
data/logs/scout_events.jsonl
```

The scout also records a `brief.evidence_available` score. More quality scores
can be added through `observability.instrumentation.score()` after defining the
quality rule and its evidence source.

## Privacy

Prompts, tool arguments, and job descriptions may contain user or employer
data. Use Langfuse masking or disable content capture for production data. The
existing response redaction protects API output; it does not automatically
redact every trace payload.

For a public deployment, set `ENVIRONMENT=production`, configure a strong
`SCOUT_API_TOKEN`, and enable `SCOUT_RATE_LIMIT_ENABLED=true`. The built-in rate
limiter is process-local; use a shared gateway or Redis-backed limiter when
running more than one API instance.
