"""Log tools: read vita3k.log, the child output and sshd.log, optionally only what was written since the last launch. Nothing here may print to stdout."""

import anyio
import json
import re
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import settings

SOURCES = ("vita3k", "stdout", "sshd")
POLL_INTERVAL = 0.2


def launch_record() -> Path:
    return settings.state_dir() / "launch.json"


def source_path(source: str) -> Path:
    data = settings.vita3k_data()
    return {
        "vita3k": data / "vita3k.log",
        "stdout": settings.state_dir() / "vita3k.out",
        "sshd": data / "fs/ux0/data/vitasshd/sshd.log",
    }[source]


def mark(path: Path) -> dict[str, int]:
    """Where the file stands now, so a later read can skip what is already in it; an absent file is at the start."""
    try:
        info = path.stat()
    except OSError:
        return {"offset": 0, "inode": 0}
    return {"offset": info.st_size, "inode": info.st_ino}


def launch_offset(source: str, path: Path) -> int:
    """Byte offset recorded by the last launch(), or 0 when none was, the file was replaced (new inode) or it shrank (truncated)."""
    try:
        recorded = json.loads(launch_record().read_text())["offsets"][source]
        info = path.stat()
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    if info.st_ino != recorded["inode"] or info.st_size < recorded["offset"]:
        return 0
    return recorded["offset"]


def read_lines(source: str, since_launch: bool) -> list[str]:
    """Lines of the source from the launch offset (or the start); an unreadable or missing file has no lines."""
    path = source_path(source)
    try:
        with path.open("rb") as handle:
            handle.seek(launch_offset(source, path) if since_launch else 0)
            return handle.read().decode(errors="replace").splitlines()
    except OSError:
        return []


def validate(tool: str, source: str, pattern: str | None) -> re.Pattern | None:
    if source not in SOURCES:
        raise ToolError(f"{tool}: source must be one of {', '.join(SOURCES)}, got {source!r}")
    if pattern is None:
        return None
    try:
        return re.compile(pattern)
    except re.error as error:
        raise ToolError(f"{tool}: pattern is not a valid regex: {error}") from error


def tail(source: str = "vita3k", pattern: str | None = None, since_launch: bool = True, max_lines: int = 50) -> dict:
    """The last max_lines lines of a log that match pattern."""
    compiled = validate("log_tail", source, pattern)
    if max_lines < 1:
        raise ToolError(f"log_tail: max_lines must be at least 1, got {max_lines}")
    lines = read_lines(source, since_launch)
    if compiled is not None:
        lines = [line for line in lines if compiled.search(line)]
    return {"source": source, "path": str(source_path(source)), "lines": lines[-max_lines:]}


async def wait(
    source: str, pattern: str, timeout: float = 30.0, since_launch: bool = True, interval: float = POLL_INTERVAL
) -> dict:
    """Poll a log until a line matches pattern; fail with the timeout and the log path when none does."""
    compiled = validate("log_wait", source, pattern)
    path = source_path(source)
    deadline = anyio.current_time() + timeout
    while True:
        lines = await anyio.to_thread.run_sync(read_lines, source, since_launch)
        match = next((line for line in lines if compiled.search(line)), None)
        if match is not None:
            return {"source": source, "path": str(path), "matched": match}
        if anyio.current_time() >= deadline:
            raise ToolError(f"log_wait: no line matching {pattern!r} within {timeout:g}s in {path}")
        await anyio.sleep(interval)
