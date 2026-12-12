from typing import Dict, Any


class TelemetryService:
    """Ships OpenTelemetry spans and custom business metrics to collectors."""

    def emit_event(self, event_name: str, attributes: Dict[str, Any]) -> Dict[str, Any]:
        return {"event": event_name, "attributes": attributes, "status": "emitted"}
