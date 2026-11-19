"""
MCP server that drives the Vita3K emulator for vita_ssh development. stdout is the MCP protocol channel: nothing here may print to it.

Run: uv run vita-mcp
"""

import json
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent
from vita_mcp import settings

mcp = MCPServer("vita")


def _encoding() -> str:
    encoding = settings.encoding()
    if encoding not in settings.ENCODINGS:
        raise ToolError(f"{settings.ENCODING_ENV} must be one of {', '.join(settings.ENCODINGS)}, got {encoding!r}")
    return encoding


def _encode(payload: object, wrap: bool = True) -> CallToolResult:
    """Encode a structured tool result per VITA_MCP_ENCODING; json keeps indented text plus structured_content, json-min sends text only."""
    encoding = _encoding()
    if payload is None:
        return CallToolResult(content=[], structured_content={"result": None} if encoding == "json" and wrap else None)
    text = json.dumps(payload, separators=(",", ":")) if encoding == "json-min" else json.dumps(payload, indent=2)
    structured = ({"result": payload} if wrap else payload) if encoding == "json" else None
    return CallToolResult(content=[TextContent(type="text", text=text)], structured_content=structured)


@mcp.tool()
async def paths() -> CallToolResult:
    """Return the resolved Vita3K binary, data root, fs root, vita3k.log and sshd.log paths and this server's state directory."""
    data = settings.vita3k_data()
    return _encode(
        {
            "bin": str(settings.vita3k_bin()),
            "data": str(data),
            "fs": str(data / "fs"),
            "vita3k_log": str(data / "vita3k.log"),
            "sshd_log": str(data / "fs/ux0/data/vitasshd/sshd.log"),
            "state": str(settings.state_dir()),
        },
        wrap=False,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
