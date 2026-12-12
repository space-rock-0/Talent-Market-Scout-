from typing import Any, Dict
from src.protocols.mcp_protocol import MCPProtocol
from src.protocols.a2a_protocol import A2AProtocol


class HybridProtocol:
    """Routes tool calls over MCP and peer-agent delegation over A2A."""

    def __init__(self):
        self.mcp = MCPProtocol()
        self.a2a = A2AProtocol()

    async def dispatch(self, channel: str, target: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if channel == "mcp":
            return await self.mcp.send(target, payload)
        return await self.a2a.send(target, payload)
