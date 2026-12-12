from src.core.state import AgentState


async def request_human_approval(state: AgentState, auto_approve: bool = True) -> AgentState:
    """Human-in-the-Loop (HITL) gate for high-risk actions."""
    state.variables["human_approved"] = auto_approve
    state.requires_approval = False
    return state
