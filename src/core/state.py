from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AgentState:
    """Typed state shared across graph nodes, memory checkpoints, and agents."""
    messages: List[Dict[str, str]] = field(default_factory=list)
    plan: List[Dict[str, Any]] = field(default_factory=list)
    current_step: int = 0
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    variables: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)
    requires_approval: bool = False

    def validate(self) -> None:
        """Check invariants before and after an agent execution step."""
        if self.current_step < 0:
            raise ValueError("current_step cannot be negative")
        if any(message.get("role") not in {"user", "assistant", "system", "tool"}
               for message in self.messages):
            raise ValueError("messages contain an unsupported role")
        if any("tool" not in call for call in self.tool_calls):
            raise ValueError("tool_calls must include a tool name")

    def snapshot(self) -> Dict[str, Any]:
        """Return a serializable state snapshot for checkpoints and telemetry."""
        self.validate()
        return {
            "messages": list(self.messages),
            "plan": list(self.plan),
            "current_step": self.current_step,
            "tool_calls": list(self.tool_calls),
            "variables": dict(self.variables),
            "history": list(self.history),
            "requires_approval": self.requires_approval,
        }

    def add_message(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})
