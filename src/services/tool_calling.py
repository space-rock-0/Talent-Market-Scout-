"""LLM-mediated job-tool execution with an offline fallback."""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.tools.job_postings import bind_job_tools, search_job_postings
from src.services.groq_model import groq_model


async def search_postings_with_model(
    query: str,
    location: str,
    lookback_days: int = 30,
    model: Any | None = None,
) -> list[dict[str, Any]]:
    """Ask a LangChain chat model to invoke the jobs tool.

    When no Groq key or model is available, invoke the same tool directly so local
    development and evaluation never require credentials.
    """
    if model is None:
        model = groq_model()
        if model is None:
            return await search_job_postings.ainvoke(
                {"query": query, "location": location, "lookback_days": lookback_days}
            )

    bound_model = bind_job_tools(model)
    response = await bound_model.ainvoke(
        [
            SystemMessage(
                content=(
                    "Use the search_job_postings tool to find relevant jobs. "
                    "Do not answer from memory."
                )
            ),
            HumanMessage(content=f"Find {query} jobs in {location} from the last {lookback_days} days."),
        ]
    )
    results: list[dict[str, Any]] = []
    for call in getattr(response, "tool_calls", []):
        if call.get("name") == search_job_postings.name:
            args = call.get("args", {})
            if not isinstance(args, dict):
                raise ValueError("Model supplied invalid jobs tool arguments")
            if args.get("query", "").strip().casefold() != query.strip().casefold():
                raise ValueError("Model changed the approved job query")
            if args.get("location", "").strip().casefold() != location.strip().casefold():
                raise ValueError("Model changed the approved job location")
            # The plan, not the model, owns the date window and API budget.
            results.extend(await search_job_postings.ainvoke(
                {"query": query, "location": location, "lookback_days": lookback_days}
            ))
            break  # A single model response can request multiple jobs calls.
    else:
        raise ValueError("Model did not call the approved jobs tool")
    return results
