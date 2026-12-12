# Talent Market Scout — Technical Write-up

## Architecture

FastAPI exposes a typed LangGraph `StateGraph`. `ScoutState` contains the validated hiring request, clarification Q&A, search plan, posting evidence, retry count, batch results, metrics, and Pydantic `MarketBrief`. Conditional edges route clear versus ambiguous requests and enough versus too-few postings. Groq calls a bound LangChain `@tool` for Adzuna, with a public Arbeitnow fallback when Adzuna is not configured. The graph uses `Send` to analyze up to 50 postings per branch. Groq reviews bounded posting data for skills and market observations; Python calculates deduplicated volume, recency, employers, pay, and canonical skill counts so numeric claims remain traceable. Pydantic validates the brief, which is rendered as JSON and Markdown with source links.

## Human in the loop

An ambiguous role or region reaches `interrupt()` with targeted questions. The API returns the thread ID and resumes its SQLite checkpoint with `Command(resume=...)`; answers are recorded in state and both brief formats. An optional second pause lets the user approve or edit the search plan. The `/scout` page handles both pauses. A LangGraph SQLite Store remembers an explicit currency for a stable user ID.

## Failure modes and limits

Adzuna errors are recorded rather than interpreted as zero demand. A local SQLite cap prevents this app from exceeding conservative API-hit limits. Searches can broaden twice, but live runs default to one attempt to protect the small quota. Predicted, invalid, missing, and mismatched-currency pay is excluded; no exchange rate is invented. Sparse descriptions can yield few skills. Groq's free tier sometimes rejects a large structured response, so batch analysis retries smaller groups and falls back to deterministic extraction with a run note; the clear live sample exercised that fallback. Postings measure demand, not candidate supply, so the hiring outlook remains a provisional proxy. An optional single-operator API token protects writes when configured; multi-user authentication and shared-host rate control require more work.

## Next steps

The two live examples are saved under `samples/`. A production version would add identity-based access, shared quota management, broader relevance and skill extraction, model cost tracing, and candidate-supply evidence. A public repository, hosted app, and recorded walkthrough remain submission steps.
