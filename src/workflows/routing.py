from src.core.state import AgentState


def route_next_step(state: AgentState) -> str:
    """Conditional edge router deciding between approval, execution, or completion."""
    if state.requires_approval:
        return "human_approval"
    if state.current_step < len(state.plan):
        return "executor"
    return "end"
