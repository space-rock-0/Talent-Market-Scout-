"""Provider-neutral tracing and LangChain callback instrumentation."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator
import os
import time
import base64

from dotenv import load_dotenv

from observability.scout_metrics import ScoutRunMetrics

try:  # Optional at import time so offline tests still run without telemetry.
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
except ImportError:  # pragma: no cover - exercised only in minimal installs
    trace = None
    Resource = TracerProvider = BatchSpanProcessor = OTLPSpanExporter = None
    Status = StatusCode = None

try:
    from langchain_core.callbacks import BaseCallbackHandler
except ImportError:  # pragma: no cover
    BaseCallbackHandler = object

try:
    from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler
    from langfuse import get_client as get_langfuse_client
except ImportError:  # pragma: no cover
    LangfuseCallbackHandler = None
    get_langfuse_client = None


_current_metrics: ContextVar[ScoutRunMetrics | None] = ContextVar(
    "scout_run_metrics", default=None
)
_tracer = trace.get_tracer("talent-market-scout") if trace else None


def _configure_langfuse_otlp_environment() -> None:
    """Point Langfuse's OTel-based SDK at the configured Langfuse region.

    Langfuse SDK 3+ uses OpenTelemetry internally. Without an explicit traces
    endpoint it falls back to localhost:4318, which silently drops generations
    when no local collector is running.
    """
    load_dotenv()
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if not public_key or not secret_key:
        return

    base_url = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com").strip().rstrip("/")
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
    if not endpoint:
        endpoint = f"{base_url}/api/public/otel/v1/traces"
        os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = endpoint

    auth = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
    existing_headers = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "").strip()
    if not existing_headers:
        os.environ["OTEL_EXPORTER_OTLP_HEADERS"] = (
            f"Authorization=Basic {auth},x-langfuse-ingestion-version=4"
        )


def configure_telemetry() -> None:
    """Export OpenTelemetry spans when an OTLP collector is configured."""
    _configure_langfuse_otlp_environment()
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip()
    if not endpoint:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if not endpoint or not trace or not TracerProvider:
        return
    try:
        headers: dict[str, str] = {}
        raw_headers = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "")
        for item in raw_headers.split(","):
            if "=" in item:
                key, value = item.split("=", 1)
                headers[key.strip()] = value.strip()
        provider = TracerProvider(resource=Resource.create({
            "service.name": os.getenv("OTEL_SERVICE_NAME", "talent-market-scout"),
        }))
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, headers=headers))
        )
        trace.set_tracer_provider(provider)
    except Exception:
        # A collector outage must not prevent the API from starting.
        return


configure_telemetry()


def set_current_metrics(metrics: ScoutRunMetrics | None) -> None:
    _current_metrics.set(metrics)


def current_metrics() -> ScoutRunMetrics | None:
    return _current_metrics.get()


def _number(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _usage(response: Any) -> tuple[int, int]:
    output = getattr(response, "llm_output", None) or {}
    usage = output.get("token_usage") or output.get("usage") or {}
    if not usage and getattr(response, "generations", None):
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
    return (
        _number(usage.get("prompt_tokens", usage.get("input_tokens", 0))),
        _number(usage.get("completion_tokens", usage.get("output_tokens", 0))),
    )


class ScoutCallbackHandler(BaseCallbackHandler):
    """Capture LLM and tool lifecycle events into the active run record."""

    def on_llm_start(self, *args: Any, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            metrics.record_llm_call()

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            input_tokens, output_tokens = _usage(response)
            metrics.record_llm_success(input_tokens, output_tokens)

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            metrics.record_llm_failure(type(error).__name__)

    def on_tool_start(self, serialized: dict[str, Any], input_str: str, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            metrics.record_tool_call(serialized.get("name", "unknown"))

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            metrics.record_tool_success(output)

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        metrics = current_metrics()
        if metrics:
            metrics.record_tool_failure(type(error).__name__)


def callbacks() -> list[Any]:
    """Return local telemetry and Langfuse callbacks when configured."""
    result: list[Any] = [ScoutCallbackHandler()]
    if LangfuseCallbackHandler and os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv(
        "LANGFUSE_SECRET_KEY"
    ):
        try:
            result.append(LangfuseCallbackHandler())
        except Exception:
            # Observability must never make a scout run fail.
            pass
    return result


def graph_config(thread_id: str) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": thread_id},
        "callbacks": callbacks(),
        "run_name": "talent-market-scout",
        "metadata": {"service": "talent-market-scout", "thread_id": thread_id},
    }


async def invoke_with_callbacks(runnable: Any, value: Any) -> Any:
    """Invoke a LangChain runnable with telemetry, preserving simple test doubles."""
    try:
        return await runnable.ainvoke(value, config={"callbacks": callbacks()})
    except TypeError as exc:
        if "config" not in str(exc).casefold():
            raise
        return await runnable.ainvoke(value)


@contextmanager
def observation(name: str, **attributes: Any) -> Iterator[Any]:
    """Create an OpenTelemetry span when the SDK is installed."""
    if _tracer is None:
        yield None
        return
    with _tracer.start_as_current_span(name) as span:
        for key, value in attributes.items():
            if value is not None:
                span.set_attribute(key, value)
        started = time.perf_counter()
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            raise
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            metrics = current_metrics()
            if metrics:
                metrics.record_span(name, elapsed)


def score(name: str, value: float, comment: str | None = None) -> None:
    metrics = current_metrics()
    if metrics:
        metrics.record_score(name, value, comment)
    if get_langfuse_client and os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv(
        "LANGFUSE_SECRET_KEY"
    ):
        try:
            get_langfuse_client().score_current_trace(
                name=name, value=value, data_type="NUMERIC", comment=comment
            )
        except Exception:
            pass
