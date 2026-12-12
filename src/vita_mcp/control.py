"""Focus-free commands for the opt-in macOS Vita3K renderer socket."""

import asyncio
import os
import struct
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from PIL import Image
from vita_mcp import vita3k

BUTTONS = {
    "select": 1,
    "start": 8,
    "up": 16,
    "right": 32,
    "down": 64,
    "left": 128,
    "l1": 256,
    "r1": 512,
    "triangle": 4096,
    "circle": 8192,
    "cross": 16384,
    "square": 32768,
}
for index, stick in enumerate(("leftstick", "rightstick")):
    for offset, direction in enumerate(("left", "right", "up", "down")):
        BUTTONS[f"{stick}_{direction}"] = 1 << (16 + index * 4 + offset)


def endpoint() -> Path:
    directory = os.environ.get("VITA_MCP_CONTROL_DIR")
    if not directory or not Path(directory).is_absolute():
        raise ToolError("Set VITA_MCP_CONTROL_DIR to a private absolute directory before launching the patched emulator.")
    running = vita3k.find_all_running(vita3k.Runtime())
    if len(running) != 1:
        raise ToolError("Expected exactly one running instance of the configured Vita3K binary.")
    root = Path(directory)
    if not root.is_dir() or root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ToolError("VITA_MCP_CONTROL_DIR must be owned by you with mode 0700.")
    path = root / f"{running[0].pid}.sock"
    if len(os.fsencode(path)) >= 104:
        raise ToolError("Use a shorter VITA_MCP_CONTROL_DIR for the macOS socket path.")
    return path


async def request(op: int, mask: int = 0, duration: int = 0) -> Image.Image | None:
    path = endpoint()
    try:
        async with asyncio.timeout(5):
            reader, writer = await asyncio.open_unix_connection(path)
            try:
                writer.write(struct.pack("!III", op, mask, duration))
                await writer.drain()
                width, height = struct.unpack("!II", await reader.readexactly(8))
                if op != 1 and (width, height) == (0, 0):
                    return None
                if op != 1 or not (0 < width <= 4096 and 0 < height <= 4096):
                    raise ToolError("Invalid control response dimensions")
                pixels = await reader.readexactly(width * height * 4)
                return Image.frombytes("RGBA", (width, height), pixels)
            finally:
                writer.close()
                await writer.wait_closed()
    except (OSError, EOFError) as exc:
        raise ToolError(f"Vita3K control unavailable or busy at {path}: {exc}") from exc


async def press(buttons: list[str], hold_ms: int) -> int:
    if not buttons or not 1 <= hold_ms <= 2000:
        raise ToolError("Provide buttons and a hold time of 1 to 2000 ms.")
    mask = 0
    for name in buttons:
        if name not in BUTTONS:
            raise ToolError(f"Unknown button {name!r}. Options: {', '.join(BUTTONS)}")
        mask |= BUTTONS[name]
    if any(mask & pair == pair for pair in (0x50, 0xA0, 3 << 16, 3 << 18, 3 << 20, 3 << 22)):
        raise ToolError("Opposing directions cannot be held together.")
    await request(2, mask, hold_ms)
    # Give edge-triggered menus time to observe the release between consecutive presses.
    await asyncio.sleep(hold_ms / 1000 + 0.04)
    return mask
