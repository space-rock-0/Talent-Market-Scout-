from src.core.state import AgentState
from src.workflows.routing import route_next_step
from src.workflows.human_approval import request_human_approval


class AgentGraphWorkflow:
    """Graph-based stateful workflow (LangGraph compatible node-edge execution)."""

    async def run(self, initial_state: AgentState) -> AgentState:
        state = initial_state
        while True:
            next_node = route_next_step(state)
            if next_node == "human_approval":
                state = await request_human_approval(state)
            elif next_node == "executor":
                state.current_step += 1
            else:
                break
        return state
