"""
MCP server that drives the Vita3K emulator for vita_ssh development. stdout is the MCP protocol channel: nothing here may print to it.

Run: uv run vita-mcp
"""

import anyio
import base64
import io
import json
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ImageContent, TextContent
from vita_mcp import control, logs, settings, vita3k

mcp = MCPServer("vita")
RUNTIME = vita3k.Runtime()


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
            "sshd_log": str(logs.source_path("sshd")),
            "state": str(settings.state_dir()),
        },
        wrap=False,
    )


def _progress(ctx: Context) -> "vita3k.Callable[[str], None]":
    """A progress callback for worker threads; a client that does not listen must not fail the tool."""
    step = {"n": 0}

    def report(message: str) -> None:
        step["n"] += 1
        try:
            anyio.from_thread.run(ctx.report_progress, float(step["n"]), None, message)
        except Exception:
            pass

    return report


@mcp.tool()
async def install(ctx: Context, vpk: str, run: bool = False, timeout: float = 30.0) -> CallToolResult:
    """Install a VPK into Vita3K. The CLI always boots the app after installing, so this quits it again once the install lands unless run is true. Returns the installed title_id."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(lambda: vita3k.install(vpk, run, timeout, RUNTIME, _progress(ctx))), wrap=False)


@mcp.tool()
async def launch(
    ctx: Context,
    title_id: str,
    frontend: str = "sdl",
    log_level: int | None = None,
    wait_for: str | None = None,
    timeout: float = 30.0,
) -> CallToolResult:
    """Quit any running Vita3K and start an installed title (9-character id such as ROM000069). wait_for is a regex that must match a vita3k.log line written after the start; the match is returned. Child output goes to a file in the state dir."""
    _encoding()
    run = lambda: vita3k.launch(title_id, frontend, log_level, wait_for, timeout, RUNTIME, _progress(ctx))  # noqa: E731
    return _encode(await anyio.to_thread.run_sync(run), wrap=False)


@mcp.tool(name="quit")
async def quit_emulator(timeout: float = 10.0) -> CallToolResult:
    """Quit every running Vita3K with SIGTERM, SIGKILL the ones still alive after timeout seconds, and fail if any survives that. Nothing running is not an error; returns the pids that were quit."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(lambda: vita3k.quit_running(RUNTIME, timeout)), wrap=False)


@mcp.tool()
async def status() -> CallToolResult:
    """Report whether Vita3K is running, with its pid, uptime in seconds and the title it was started with."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(lambda: vita3k.status(RUNTIME)), wrap=False)


@mcp.tool()
async def titles() -> CallToolResult:
    """List the installed apps (title_id, title, ux0 path) read from fs/ux0/app/*/sce_sys/param.sfo."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(vita3k.titles))


@mcp.tool()
async def delete(title_id: str, timeout: float = 30.0) -> CallToolResult:
    """Delete an installed title with Vita3K's -d flag, quitting a running emulator first."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(lambda: vita3k.delete(title_id, timeout, RUNTIME)), wrap=False)


@mcp.tool()
async def deploy(ctx: Context, vpk: str, title_id: str, wait_for: str | None = None, timeout: float = 30.0) -> CallToolResult:
    """Install a VPK, launch title_id and optionally wait for a vita3k.log regex, in one call for the build-and-check loop."""
    _encoding()
    run = lambda: vita3k.deploy(vpk, title_id, wait_for, timeout, RUNTIME, _progress(ctx))  # noqa: E731
    return _encode(await anyio.to_thread.run_sync(run), wrap=False)


@mcp.tool()
async def log_tail(
    source: str = "vita3k", pattern: str | None = None, since_launch: bool = True, max_lines: int = 50
) -> CallToolResult:
    """Last max_lines lines of a log, optionally only those matching a regex. source is vita3k (vita3k.log), stdout (the child output in the state dir) or sshd (ux0:data/vitasshd/sshd.log). since_launch skips what was written before the last launch."""
    _encoding()
    return _encode(await anyio.to_thread.run_sync(lambda: logs.tail(source, pattern, since_launch, max_lines)), wrap=False)


@mcp.tool()
async def log_wait(source: str, pattern: str, timeout: float = 30.0, since_launch: bool = True) -> CallToolResult:
    """Wait until a line of the log matches a regex and return it; fails with the timeout and the log path otherwise. Sources and since_launch are as for log_tail."""
    _encoding()
    return _encode(await logs.wait(source, pattern, timeout, since_launch), wrap=False)


@mcp.tool()
async def press(buttons: list[str], hold_ms: int = 100) -> CallToolResult:
    """Hold Vita buttons or stick directions (e.g. cross, leftstick_right) in patched Vita3K without desktop input."""
    _encoding()
    await control.press(buttons, hold_ms)
    return _encode({"buttons": buttons, "hold_ms": hold_ms}, wrap=False)


@mcp.tool()
async def screenshot() -> CallToolResult:
    """Capture the patched emulator's rendered game surface as an inline PNG."""
    frame = await control.request(1)
    stream = io.BytesIO()
    frame.save(stream, format="PNG")
    return CallToolResult(
        content=[ImageContent(type="image", mime_type="image/png", data=base64.b64encode(stream.getvalue()).decode())]
    )


@mcp.tool()
async def pixel(x: int, y: int) -> CallToolResult:
    """Read a rendered pixel at top-left-relative coordinates in patched Vita3K."""
    frame = await control.request(1)
    if not (0 <= x < frame.width and 0 <= y < frame.height):
        raise ToolError("Pixel outside the rendered surface")
    return _encode({"x": x, "y": y, "rgba": bytes(frame.getpixel((x, y))).hex()}, wrap=False)


@mcp.tool()
async def request_quit() -> CallToolResult:
    """Ask the patched SDL frontend to close via its event loop without sending a process signal."""
    _encoding()
    await control.request(3)
    return _encode({"requested": True}, wrap=False)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
