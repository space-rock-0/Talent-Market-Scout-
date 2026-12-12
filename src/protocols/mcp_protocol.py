from typing import Any, Dict
from src.protocols.base_protocol import BaseProtocol


class MCPProtocol(BaseProtocol):
    """Model Context Protocol (MCP) client adapter for standardized tool/resource servers."""

    async def send(self, target: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"protocol": "MCP", "server": target, "status": "ok", "response": payload}
