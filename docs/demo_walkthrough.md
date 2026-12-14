# Demo walkthrough script (2–3 minutes)

## 0:00–0:35 — Graph and state

Open `src/core/scout_state.py` and `src/workflows/scout_graph.py`. Explain that the typed request, Q&A, search plan, posting evidence, retry count, batch results, and brief travel through one `StateGraph`. Show the two conditional routes: clarification and posting sufficiency.

## 0:35–1:05 — Human pause

Open `/scout` or the `test_ambiguous_request_pauses_and_resumes_on_same_thread` test. Use “Engineer, Texas” and answer “software, Austin.” Point to `interrupt()`, the thread ID, SQLite checkpoint, and `Command(resume=...)`. The second pause allows search-plan edits.

## 1:05–1:40 — Tool and evidence

Show `search_job_postings` as a LangChain `@tool` bound to Groq. The model chooses title and location variants in the plan; code validates the tool arguments and runs eligible providers concurrently. Explain the local Adzuna quota cap. Open `samples/clear/brief.json`: 51 Bangalore postings, all recent, each with a source URL. Four comparable salary ranges support a provisional pay band.

## 1:40–2:15 — Analysis and output

Show the `Send` fan-out into 50-posting batches and the structured Groq analysis. Python merges counts and annualized pay, and Pydantic validates the final JSON/Markdown. Open `samples/ambiguous/brief.md` to show Q&A, confidence tags, outlook, and source links.

## 2:15–2:40 — Failure modes and trade-offs

Explain the deterministic fallback recorded after Groq rate limiting, the initial search plus at most two broadened retries, and why job postings indicate demand but cannot establish candidate supply. Mention the SQLite checkpoint/Store and the single-operator token boundary. In the clear sample, no skill reached the recommendation threshold; do not claim an unsupported skill requirement.

Record the screen with the code and sample files visible. Verify the final 2–3 minute link in a signed-out browser before submitting.
