# Assessment implementation audit

This file records observed implementation state. It is not a claim of submission readiness.

## Working and tested locally

- Typed `ScoutState` and explicit LangGraph `StateGraph` with conditional clarify and posting-count routing.
- Clarification pause through `interrupt()`, same-thread resume through `Command(resume=...)`, an optional plan-approval pause, and SQLite checkpoints that survive server restarts.
- Adzuna `@tool` bound to Groq, one-tool-call enforcement per search attempt, and a default limit of one live search per run. A persistent local quota guard caps attempted Adzuna hits.
- Relevance filtering, deduplication, annualized pay in one currency, canonical skill counting, JSON/Markdown brief with source links, source-error reporting, and deterministic fallback.
- LangGraph `Send` fans out 50-posting batches. Groq reviews each batch with structured output under a 25-second timeout, then falls back to deterministic extraction on error. A LangGraph SQLite Store remembers currency for a stable user ID.
- Two fresh live samples, clear and ambiguous, under `samples/`. The clear Bangalore brief analyzed 51 postings; the clarified Austin brief analyzed 15. Both include source records, provisional pay bands, and the ambiguous Q&A.
- Local `/scout` browser form, API tests, mocked failure tests, and golden/eval scenarios. The HTML was served in a test; browser interaction was not visually verified.

## Guardrail scope

- API rejects a small set of prompt-injection phrases in request fields and supplied postings. This is pattern matching, not a comprehensive prompt-injection defense.
- Model-proposed jobs tool arguments must match the approved query and location. The plan supplies the date window. One model turn can execute one jobs tool call.
- Search-plan edits are whitelisted and validated before resume. Request lengths and posting-list size are bounded.
- JSON and Markdown responses redact SSN-shaped numbers, email addresses, and common API-key prefixes. This is limited pattern redaction, not a general PII classifier.
- Raw unexpected provider exception text is excluded from user-visible run notes. The `.env` file is ignored; `.env.example` contains no filled secret fields.
- A configured `SCOUT_API_TOKEN` protects scout POST routes. Optional in-process per-client rate limiting is available with `SCOUT_RATE_LIMIT_ENABLED=true`. Local Adzuna hit limits persist in SQLite. These remain single-process controls; per-user authentication, distributed rate limiting, abuse monitoring, general PII detection, and model-output factual verification still require deployment infrastructure and policy decisions. Do not present this as a secure multi-user service without those controls.

## Model, tool, and agent boundaries

- The scout is a LangGraph pipeline. Its nodes are not subclasses of the template's `BaseAgent`; `BaseAgent`'s think/act/observe contract is used by the separate generic `/chat` endpoint.
- Groq's `openai/gpt-oss-20b` is called for jobs tool selection and, separately, a strict Pydantic `BriefNarrative` with summary and outlook reason. The final `MarketBrief` is Pydantic-validated, but the full brief is assembled from deterministic evidence and that narrative, not generated as one model output.
- Groq reads bounded snippets from posting batches for skill review; Python computes the final numeric metrics and checks skill evidence against those snippets. Its free-tier structured response can fail on large batches, as the clear sample shows; deterministic extraction is noted in the brief.
- Posting volume measures employer demand, not candidate availability. The outlook label remains a heuristic and cannot establish actual time-to-hire from these data alone.

## Still required for a complete submission

- Verify the full browser start/pause/resume/approval path visually. The HTML and API paths pass automated tests, but native browser control was unavailable in this environment.
- Create a public Git repository, verify secret/confidential-file exclusions, record the 2–3 minute demo, and verify anonymous access to submission links. Deployment is optional.
- The two live samples contain four and five comparable disclosed-pay ranges respectively; the salary bands are marked provisional. Sparse description snippets leave the clear sample without a sufficiently supported skill recommendation. A fuller-description source or a broader successful live search would strengthen that part of the demonstration.
- Richer multi-user security, full model-cost tracing, and candidate-supply evidence remain outside the current prototype.
