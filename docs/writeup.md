# Talent Market Scout — Technical Write-up

## Architecture

FastAPI exposes a typed LangGraph `StateGraph`. `ScoutState` contains the validated hiring request, clarification Q&A, search plan, posting evidence, retry count, batch results, metrics, and Pydantic `MarketBrief`. Conditional edges route clear versus ambiguous requests and enough versus too-few postings. Groq calls a bound LangChain `@tool` for Adzuna, with a public Arbeitnow fallback when Adzuna is not configured. The graph uses `Send` to analyze up to 50 postings per branch. Groq reviews bounded posting data for skills and market observations; Python calculates deduplicated volume, recency, employers, pay, and canonical skill counts so numeric claims remain traceable. Pydantic validates the brief, which is rendered as JSON and Markdown with source links.

## Human in the loop

An ambiguous role or region reaches `interrupt()` with targeted questions. The API returns the thread ID and resumes its SQLite checkpoint with `Command(resume=...)`; answers are recorded in state and both brief formats. An optional second pause lets the user approve or edit the search plan. The `/scout` page handles both pauses. A LangGraph SQLite Store remembers an explicit currency for a stable user ID.

## Failure modes and limits

Adzuna errors and local quota limits are recorded rather than interpreted as zero demand. The API allows an initial search and up to two broadened retries; the sample generator can use a smaller budget. Predicted, invalid, missing, and mismatched-currency pay is excluded; no exchange rate is invented. Salary bands based on fewer than 15 disclosed ads are marked provisional. Skills require three supporting ads and approximately 10% of the sample before they appear in recommendations. Sparse descriptions can therefore leave that recommendation empty. Groq's free tier sometimes rate-limits structured output; batch analysis times out after 25 seconds and falls back to deterministic extraction with a run note. Postings measure demand, not candidate supply, so the hiring outlook remains a provisional proxy. An optional single-operator API token protects writes when configured; multi-user authentication and shared-host rate control require more work.

## Next steps

The two fresh live examples are saved under `samples/`: 51 Data Analyst postings in Bangalore and 15 software Engineer postings in Austin after an Engineer/Texas clarification. Four and five comparable pay ranges respectively support provisional bands. The clear run's skill evidence was too sparse to recommend a skill. The model drafted the search plan and invoked one bound jobs tool; provider fan-out and numeric claims are controlled by code. A production version would add identity-based access, shared quota management, fuller posting descriptions, and candidate-supply evidence. A public repository, hosted app, and recorded walkthrough remain submission steps.
