"""
MCP server that drives the Vita3K emulator for vita_ssh development. stdout is the MCP protocol channel: nothing here may print to it.

Run: uv run vita-mcp
"""

import anyio
import base64
import io
import json
import threading
import time
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, ImageContent, TextContent
from pathlib import Path
from vita_mcp import control, harness, logs, route as route_lib, settings, vita3k

mcp = MCPServer("vita")
RUNTIME = vita3k.Runtime()
ROUTE_LOCK = threading.Lock()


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


def _running_title() -> str | None:
    return vita3k.status(RUNTIME).get("title_id")


async def _harness(payload: dict[str, object], variant: str | None, timeout: float, mutating: bool = True) -> CallToolResult:
    _encoding()
    run = lambda: harness.run(payload, variant, timeout, mutating, _running_title)  # noqa: E731
    return _encode(await anyio.to_thread.run_sync(run), wrap=False)


@mcp.tool()
async def state(variant: str | None = None, timeout: float = 10.0) -> CallToolResult:
    """Read the game's state through the debug command queue (screen, phase, tick, player.position as [x, z], tier, stage, health, enemies, spawns, invulnerable). Read-only: the top-level assisted is the game's own flag, true once earlier harness commands changed the run, null if the game omitted it. variant is offline (MBVK00009) or forest (MBVK00008); omitted, it follows the running title. Needs the dedicated harness profile and a COMBAT_HARNESS build."""
    return await _harness(harness.build_state(), variant, timeout, mutating=False)


@mcp.tool()
async def teleport(
    position: list[float] | None = None, cell: list[int] | None = None, variant: str | None = None, timeout: float = 10.0
) -> CallToolResult:
    """Move the player. Give exactly one of position ([x, z]: the Vita preview is planar, unlike the PC [x, y, z]) or cell ([cx, cz], Forest grid 0 to 14, the cell center). The game refuses spots outside the map or when the player is not in play. Assisted: the output has assisted true."""
    return await _harness(harness.build_teleport(position, cell), variant, timeout)


@mcp.tool()
async def invulnerable(on: bool, variant: str | None = None, timeout: float = 10.0) -> CallToolResult:
    """Make enemy hits stop costing shield or health (on) or restore normal damage (off); the next run start also restores it. Assisted."""
    return await _harness(harness.build_invulnerable(on), variant, timeout)


@mcp.tool()
async def spawns(on: bool, variant: str | None = None, timeout: float = 10.0) -> CallToolResult:
    """Allow ambient and final-swarm spawns (on) or stop them (off). Enemies already alive stay; the next run start turns spawns back on. Assisted."""
    return await _harness(harness.build_spawns(on), variant, timeout)


@mcp.tool()
async def kill_enemies(target: str, variant: str | None = None, timeout: float = 10.0) -> CallToolResult:
    """Kill the nearest enemy (nearest), every live enemy (all) or every boss (bosses) through the game's normal defeat rules. Returns found, killed, bossesFound, stageBossDied, truncated and up to 8 enemies. Assisted."""
    return await _harness(harness.build_kill_enemies(target), variant, timeout)


@mcp.tool()
async def interact(
    type: str | None = None,
    max_distance: float | None = None,
    force: bool = False,
    variant: str | None = None,
    timeout: float = 10.0,
) -> CallToolResult:
    """Press interact through the game's own rules. type is an optional substring of shrine, final-arena, portal or victory-exit (optional on the Vita: only the one interactable on offer is a candidate); max_distance limits the range. interacted:false with ok true means the game refused. force exists only to be refused: the preview never skips interaction rules. Assisted even when nothing was interacted."""
    return await _harness(harness.build_interact(type, max_distance, force), variant, timeout)


@mcp.tool()
async def dismiss_levelup(choice: int = 0, variant: str | None = None, timeout: float = 10.0) -> CallToolResult:
    """Pick the upgrade at zero-based index choice in the open level-up panel. With no panel open it succeeds and changes nothing (dialogWasOpen false). Assisted."""
    return await _harness(harness.build_dismiss_levelup(choice), variant, timeout)


@mcp.tool()
async def load(
    character: str | None = None,
    tier: int | None = None,
    stage: int | None = None,
    seed: int | None = None,
    level: str | None = None,
    map: int | None = None,
    unseeded: bool = False,
    variant: str | None = None,
    timeout: float = 10.0,
) -> CallToolResult:
    """Start a run through the character screen's path. character is Sir Oofie, Fox or CL4NK (case and punctuation ignored), tier 0 to 2, stage 0 up to the tier (a later stage is reached by playing the earlier ones through the game's rules), seed the starting seed; omitted fields keep the character screen's choice and a clock-derived seed. level, map and unseeded are PC arguments and are refused before anything is sent. The game saves progress for the run, so use only the dedicated profile. Assisted."""
    return await _harness(harness.build_load(character, tier, stage, seed, level, map, unseeded), variant, timeout)


def _route_variant(variant: str | None) -> str:
    if variant is None:
        running = _running_title()
        variant = next((name for name, (title_id, _) in harness.APPS.items() if title_id == running), None)
        if variant is None:
            raise ToolError("no harness-capable title is running; pass variant offline")
    if variant != "offline":
        raise ToolError("routes need the offline title: the forest title has one character and no tiers")
    return variant


def _evidence_dir(evidence_dir: str | None) -> Path:
    if evidence_dir is None:
        path = settings.state_dir() / "routes" / f"route-{time.time_ns()}"
    else:
        path = Path(evidence_dir)
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as error:
        raise ToolError(f"evidence_dir {path} cannot be created: {error}") from error
    return path


def _route_driver(
    variant: str, evidence: Path, progress: "vita3k.Callable[[str], None]", cancel: threading.Event, mode: str
) -> route_lib.Driver:
    """The route's hands on the real game: controller input and frames from the control socket, state and commands from the queue."""

    def press(buttons: list[str], hold_ms: int) -> None:
        anyio.from_thread.run(control.press, buttons, hold_ms)

    def read_state() -> dict:
        return harness.run(harness.build_state(), variant, 10.0, False, _running_title)["result"]

    def command(payload: dict[str, object]) -> dict:
        return harness.run(payload, variant, 10.0, True, _running_title)["result"]

    def screenshot(label: str) -> str:
        frame = anyio.from_thread.run(control.request, 1)
        path = evidence / f"{label}.png"
        frame.save(path, format="PNG")
        return str(path)

    return route_lib.Driver(
        press=press,
        state=read_state,
        screenshot=screenshot,
        command=command if mode == "assisted" else None,
        clock=time.monotonic,
        sleep=time.sleep,
        progress=progress,
        cancelled=cancel.is_set,
    )


@mcp.tool()
async def play_route(
    ctx: Context,
    route: str = "forest",
    character: str = "Sir Oofie",
    tier: int = 0,
    first_stage: int = 0,
    last_stage: int | None = None,
    mode: str = "played",
    upgrades: list[int] | None = None,
    stage_seconds: float = 240.0,
    max_seconds: float = 900.0,
    stuck_window: float = 6.0,
    evidence_dir: str | None = None,
    variant: str | None = None,
) -> CallToolResult:
    """Play a scripted route through the offline preview and return per-stage outcomes, timings and evidence screenshot paths. Blocks until the route ends, with progress notifications; max_seconds (at most 3600) caps the whole route and stage_seconds each stage. route is forest (desert and graveyard are reported as missing). character is Sir Oofie, Fox or CL4NK. tier is 0 to 2 for displayed Tier 1 to 3, the same numbering as state and load; stages run from first_stage to last_stage (default the tier's last), stage 0 up to the tier. mode played uses only controller input plus read-only state, starts through the menus, starts at stage 0 and reports a locked tier or character instead of working around it; it fails with cause assisted if the game's own state.assisted is not false at the end. mode assisted starts with load (which bypasses unlock checks, stated in the result) and may use teleport, interact, kill_enemies and dismiss_levelup, every one listed in assisted_commands. upgrades is the zero-based level-up offer indexes, cycled (default [0]). A failed route is a result with ok false, stage_reached, cause (death, stuck, timeout, locked, unexpected, assisted, error or cancelled) and recovery: the game is returned to the title screen by Start presses, or recovery.recovered is false with a relaunch hint. evidence_dir is an absolute directory, default a new one under the state directory. Needs the dedicated harness profile, a COMBAT_HARNESS offline build and the patched emulator's control socket."""
    _encoding()
    request = route_lib.plan(
        route, character, tier, first_stage, last_stage, mode, upgrades or [0], stage_seconds, max_seconds, stuck_window
    )
    if evidence_dir is not None and not Path(evidence_dir).is_absolute():
        raise ToolError("evidence_dir must be an absolute path")
    data = harness.profile()
    resolved = _route_variant(variant)
    harness.queue_root(data, resolved, _running_title)
    control.endpoint()
    if ROUTE_LOCK.locked():
        raise ToolError("a route is already running; wait for it to end or cancel the call")
    evidence = _evidence_dir(evidence_dir)
    cancel = threading.Event()
    driver = _route_driver(resolved, evidence, _progress(ctx), cancel, request.mode)
    if not ROUTE_LOCK.acquire(blocking=False):
        raise ToolError("a route is already running; wait for it to end or cancel the call")

    def work() -> dict:
        try:
            return route_lib.play(request, driver)
        finally:
            ROUTE_LOCK.release()

    try:
        result = await anyio.to_thread.run_sync(work, abandon_on_cancel=True)
    finally:
        cancel.set()
    return _encode({**result, "variant": resolved, "evidence_dir": str(evidence)}, wrap=False)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
