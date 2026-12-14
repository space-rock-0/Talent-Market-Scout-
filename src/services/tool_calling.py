"""LLM-mediated job-tool execution with an offline fallback."""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.tools.job_postings import bind_job_tools, search_job_postings
from src.services.groq_model import groq_model
from observability.instrumentation import current_metrics, invoke_with_callbacks, observation


async def search_postings_with_model(
    query: str,
    location: str,
    lookback_days: int = 30,
    work_mode: str | None = None,
    model: Any | None = None,
) -> list[dict[str, Any]]:
    """Ask a LangChain chat model to invoke the jobs tool.

    When no Groq key or model is available, invoke the same tool directly so local
    development and evaluation never require credentials.
    """
    tool_args = {"query": query, "location": location, "lookback_days": lookback_days}
    if work_mode:
        tool_args["work_mode"] = work_mode
    metrics = current_metrics()

    async def direct_search() -> list[dict[str, Any]]:
        """Call the approved source without asking an LLM to select the tool."""
        if metrics:
            metrics.record_tool_call(search_job_postings.name)
        try:
            with observation("tool.search_job_postings", tool_name=search_job_postings.name,
                             query=query, location=location):
                result = await search_job_postings.ainvoke(tool_args)
            if metrics:
                metrics.record_tool_success(result)
            return result
        except Exception as exc:
            if metrics:
                metrics.record_tool_failure(type(exc).__name__)
            raise

    if model is None:
        model = groq_model()
        if model is None:
            return await direct_search()

    try:
        bound_model = bind_job_tools(model)
        response = await invoke_with_callbacks(bound_model,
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
    except Exception:
        # Groq is an optional selector. A provider outage must not turn a valid
        # approved jobs request into a false zero-postings result.
        metrics = current_metrics()
        if metrics:
            metrics.fallbacks += 1
        return await direct_search()
    results: list[dict[str, Any]] = []
    for call in getattr(response, "tool_calls", []):
        if call.get("name") == search_job_postings.name:
            args = call.get("args", {})
            if not isinstance(args, dict):
                if metrics:
                    metrics.fallbacks += 1
                return await direct_search()
            if args.get("query", "").strip().casefold() != query.strip().casefold():
                if metrics:
                    metrics.fallbacks += 1
                return await direct_search()
            if args.get("location", "").strip().casefold() != location.strip().casefold():
                if metrics:
                    metrics.fallbacks += 1
                return await direct_search()
            # The plan, not the model, owns the date window and API budget.
            results.extend(await direct_search())
            break  # A single model response can request multiple jobs calls.
    else:
        metrics = current_metrics()
        if metrics:
            metrics.fallbacks += 1
        return await direct_search()
    return results
