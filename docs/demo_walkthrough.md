# Demo walkthrough script (2–3 minutes)

## 0:00–0:35 — Graph and state

Open `src/core/scout_state.py` and `src/workflows/scout_graph.py`. Explain that the typed request, Q&A, search plan, posting evidence, retry count, batch results, and brief travel through one `StateGraph`. Show the two conditional routes: clarification and posting sufficiency.

## 0:35–1:05 — Human pause

Open `/scout` or the `test_ambiguous_request_pauses_and_resumes_on_same_thread` test. Use “Engineer, Texas” and answer “software, Austin.” Point to `interrupt()`, the thread ID, SQLite checkpoint, and `Command(resume=...)`. The second pause allows search-plan edits.

## 1:05–1:40 — Tool and evidence

Show `search_job_postings` as a LangChain `@tool` bound to Groq. Explain the one-hit default and persistent local quota cap. Open `samples/clear/brief.json`: 48 London postings, 46 recent, each with a source URL. Explain why pay is absent: Adzuna marked the returned salary figures as predicted.

## 1:40–2:15 — Analysis and output

Show the `Send` fan-out into 50-posting batches and the structured Groq analysis. Python merges counts and annualized pay, and Pydantic validates the final JSON/Markdown. Open `samples/ambiguous/brief.md` to show Q&A, confidence tags, outlook, and source links.

## 2:15–2:40 — Failure modes and trade-offs

Explain the deterministic fallback after malformed Groq output, the one-search default that protects the Adzuna quota, and why job postings indicate demand but cannot establish candidate supply. Mention the SQLite checkpoint/Store and the single-operator token boundary.

Record the screen with the code and sample files visible. Verify the final 2–3 minute link in a signed-out browser before submitting.
