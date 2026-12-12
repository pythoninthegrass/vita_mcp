import asyncio
import base64
import io
import struct
from mcp.client import Client
from PIL import Image
from vita_mcp import server


async def test_focus_free_tools(tmp_path, monkeypatch):
    from vita_mcp import control

    monkeypatch.chdir(tmp_path)
    path = "socket"
    monkeypatch.setattr(control, "endpoint", lambda: path)
    requests = []

    async def serve(reader, writer):
        packet = struct.unpack("!III", await reader.readexactly(12))
        requests.append(packet)
        if packet[0] == 1:
            writer.write(struct.pack("!II", 2, 1) + bytes.fromhex("112233ff445566ff"))
        else:
            writer.write(bytes(8))
        await writer.drain()
        writer.close()

    async with await asyncio.start_unix_server(serve, path), Client(server.mcp) as client:
        for buttons in [["invalid"], [], ["leftstick_left", "leftstick_right"]]:
            assert (await client.call_tool("press", {"buttons": buttons})).is_error
        assert not requests
        assert not (await client.call_tool("press", {"buttons": ["cross", "leftstick_right"], "hold_ms": 40})).is_error
        assert requests == [(2, 0x24000, 40)]
        result = await client.call_tool("screenshot", {})
        image = Image.open(io.BytesIO(base64.b64decode(result.content[0].data)))
        assert image.getpixel((1, 0)) == (68, 85, 102, 255)
        pixel = await client.call_tool("pixel", {"x": 0, "y": 0})
        assert "112233ff" in pixel.content[0].text
        assert (await client.call_tool("pixel", {"x": 2, "y": 0})).is_error
        assert not (await client.call_tool("request_quit", {})).is_error
        assert requests[-1] == (3, 0, 0)


async def test_no_socket_never_falls_back_to_desktop():
    async with Client(server.mcp) as client:
        result = await client.call_tool("press", {"buttons": ["start"]})
        assert result.is_error
        assert "VITA_MCP_CONTROL_DIR" in result.content[0].text
