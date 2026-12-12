"""Allow only the scout's own Pydantic types in graph checkpoints."""

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer


def scout_serializer() -> JsonPlusSerializer:
    classes = (
        "HiringRequest", "SearchPlan", "JobPosting", "MarketBrief",
        "MarketInsight", "Recommendations", "HiringOutlook", "RunNotes",
        "EvidenceRef", "ScoutIntake",
    )
    allowed = [("src.core.scout_state", name) for name in classes]
    return JsonPlusSerializer(allowed_msgpack_modules=allowed, allowed_json_modules=allowed)
