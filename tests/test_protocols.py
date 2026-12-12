import asyncio
from src.protocols.custom_protocols.hybrid_protocol import HybridProtocol


def test_hybrid_protocol_routing():
    proto = HybridProtocol()
    res = asyncio.run(proto.dispatch("mcp", "filesystem", {"op": "list"}))
    assert res["protocol"] == "MCP"
