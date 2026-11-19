"""Vita3K CLI lifecycle: process discovery, install, launch, quit, status, titles, delete and deploy. Nothing here may print to stdout."""

import json
import os
import re
import signal
import struct
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import settings

TITLE_ID_PATTERN = re.compile(r"[A-Z0-9]{9}")
INSTALLED_PATTERN = re.compile(r"\[([A-Z0-9]{9})\] installed successfully")
RUN_ARGUMENT = re.compile(r"(?:^|\s)-r\s+(\S+)")
DEVICES = ("ux0", "ur0", "uma0", "xmc0", "imc0", "grw0", "vs0", "os0", "pd0", "sa0", "tm0", "ud0")
FRONTENDS = ("sdl", "qt")
POLL_INTERVAL = 0.2
LOG_TAIL_LINES = 5
PSF_MAGIC = b"\0PSF"
PSF_STRING_FORMATS = (0x0004, 0x0204)
PSF_INT_FORMAT = 0x0404

# Popen objects of detached children, kept so a finished emulator is reaped instead of lingering as a zombie.
_children: dict[int, subprocess.Popen] = {}


@dataclass(frozen=True)
class Proc:
    pid: int
    uptime: float
    command: str


def parse_etime(etime: str) -> int:
    """Seconds from ps's [[dd-]hh:]mm:ss elapsed-time field."""
    days, _, clock = etime.rpartition("-")
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds + (int(days) * 86400 if days else 0)


def parse_ps(output: str) -> list[Proc]:
    procs = []
    for line in output.splitlines():
        match = re.match(r"\s*(\d+)\s+(\S+)\s+(.*\S)", line)
        if match:
            procs.append(Proc(int(match[1]), float(parse_etime(match[2])), match[3]))
    return procs


def list_processes() -> list[Proc]:
    for pid, child in list(_children.items()):
        if child.poll() is not None:
            del _children[pid]
    out = subprocess.run(["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, check=True).stdout
    return parse_ps(out)


def spawn_detached(argv: list[str], out: Path) -> int:
    """Start argv in its own session with stdin closed and stdout/stderr in a file, never inherited from the protocol channel."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as sink:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT, start_new_session=True)
    _children[child.pid] = child
    return child.pid


@dataclass
class Runtime:
    """The clock, sleep, process table, signal and spawn seams, so tests control time and never touch a real process."""

    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    processes: Callable[[], list[Proc]] = list_processes
    kill: Callable[[int, int], None] = field(default=lambda pid, sig: os.kill(pid, sig))
    spawn: Callable[[list[str], Path], int] = spawn_detached


def validate_title_id(tool: str, title_id: str) -> None:
    if not TITLE_ID_PATTERN.fullmatch(title_id):
        raise ToolError(f"{tool}: title_id must be 9 uppercase letters or digits, got {title_id!r}")


def require_binary(tool: str) -> Path:
    binary = settings.vita3k_bin()
    if not binary.is_file():
        raise ToolError(f"{tool}: Vita3K binary not found at {binary}; set VITA3K_BIN to the executable")
    return binary


def compile_wait_for(tool: str, wait_for: str | None) -> re.Pattern | None:
    if wait_for is None:
        return None
    try:
        return re.compile(wait_for)
    except re.error as error:
        raise ToolError(f"{tool}: wait_for is not a valid regex: {error}") from error


def fs_root() -> Path:
    return settings.vita3k_data() / "fs"


def host_path(vita_path: str, tool: str = "host_path") -> Path:
    """Map a Vita path such as ux0:data/x to the host file under the emulator's fs/ directory."""
    device, separator, rest = vita_path.partition(":")
    if not separator or device not in DEVICES:
        raise ToolError(f"{tool}: unknown device in path {vita_path!r}; expected one of {', '.join(DEVICES)} followed by ':'")
    if ".." in rest.split("/"):
        raise ToolError(f"{tool}: path {vita_path!r} escapes its device")
    return fs_root() / device / rest.lstrip("/")


def parse_sfo(data: bytes) -> dict[str, str | int]:
    """Read the key/value entries of a PSF (param.sfo) file."""
    if data[:4] != PSF_MAGIC:
        raise ValueError("not a PSF file")
    try:
        _, _, key_start, data_start, count = struct.unpack_from("<4sIIII", data)
        entries: dict[str, str | int] = {}
        for index in range(count):
            key_offset, fmt, length, _, data_offset = struct.unpack_from("<HHIII", data, 20 + 16 * index)
            key_begin = key_start + key_offset
            key = data[key_begin : data.index(b"\0", key_begin)].decode()
            raw = data[data_start + data_offset : data_start + data_offset + length]
            if fmt in PSF_STRING_FORMATS:
                entries[key] = raw.rstrip(b"\0").decode()
            elif fmt == PSF_INT_FORMAT:
                entries[key] = struct.unpack("<I", raw)[0]
        return entries
    except (struct.error, ValueError, UnicodeDecodeError) as error:
        raise ValueError(f"truncated or malformed PSF file: {error}") from error


def titles() -> list[dict[str, str]]:
    """Installed apps under fs/ux0/app, read from each sce_sys/param.sfo."""
    app_root = fs_root() / "ux0/app"
    if not app_root.is_dir():
        return []
    found = []
    for directory in sorted(app_root.iterdir()):
        try:
            sfo = parse_sfo((directory / "sce_sys/param.sfo").read_bytes())
        except (OSError, ValueError):
            continue
        found.append(
            {
                "title_id": str(sfo.get("TITLE_ID", directory.name)),
                "title": str(sfo.get("TITLE", "")),
                "path": f"ux0:app/{directory.name}",
            }
        )
    return found


def log_path() -> Path:
    return settings.vita3k_data() / "vita3k.log"


def reset_log() -> None:
    """Remove the previous run's log; Vita3K truncates vita3k.log on every start, so a size recorded earlier would point past the new log's head."""
    log_path().unlink(missing_ok=True)


def log_text() -> str:
    try:
        return log_path().read_text(errors="replace")
    except FileNotFoundError:
        return ""


def _log_tail() -> str:
    lines = log_text().splitlines()[-LOG_TAIL_LINES:]
    return " | ".join(lines) if lines else "(no log lines)"


def _alive(rt: Runtime, pid: int) -> bool:
    return any(proc.pid == pid for proc in rt.processes())


def find_all_running(rt: Runtime) -> list[Proc]:
    """Every process whose command line names the configured Vita3K binary."""
    binary = str(settings.vita3k_bin())
    return [
        proc
        for proc in rt.processes()
        if proc.command == binary
        or proc.command.startswith(binary + " ")
        or f" {binary} " in proc.command
        or proc.command.endswith(" " + binary)
    ]


def find_running(rt: Runtime) -> Proc | None:
    return next(iter(find_all_running(rt)), None)


def _signal(rt: Runtime, pid: int, sig: signal.Signals, tool: str) -> None:
    try:
        rt.kill(pid, sig)
    except ProcessLookupError:
        pass
    except PermissionError as error:
        raise ToolError(f"{tool}: not allowed to signal Vita3K pid {pid}: {error}") from error


def _wait_gone(rt: Runtime, pids: list[int], timeout: float) -> list[int]:
    """Block until none of pids is in the process table or the timeout passes; returns the survivors."""
    deadline = rt.clock() + timeout
    while True:
        alive = {proc.pid for proc in rt.processes()}
        survivors = [pid for pid in pids if pid in alive]
        if not survivors or rt.clock() >= deadline:
            return survivors
        rt.sleep(POLL_INTERVAL)


def quit_running(rt: Runtime, timeout: float = 10.0, tool: str = "quit") -> dict:
    """SIGTERM every running Vita3K, wait for them to go, SIGKILL the survivors and fail if any still outlives that; nothing running counts as quit."""
    pids = [proc.pid for proc in find_all_running(rt)]
    if not pids:
        return {"quit": False}
    for pid in pids:
        _signal(rt, pid, signal.SIGTERM, tool)
    survivors = _wait_gone(rt, pids, timeout)
    sent = "SIGTERM"
    if survivors:
        sent = "SIGKILL"
        for pid in survivors:
            _signal(rt, pid, signal.SIGKILL, tool)
        survivors = _wait_gone(rt, survivors, timeout)
    if survivors:
        raise ToolError(f"{tool}: Vita3K still running after SIGKILL (pids {survivors})")
    return {"quit": True, "pids": pids, "signal": sent}


def _wait_for_log(pattern: re.Pattern, timeout: float, rt: Runtime, pid: int) -> re.Match | None:
    """Poll the log text for pattern until it matches, the timeout passes or the process exits."""
    deadline = rt.clock() + timeout
    while True:
        match = pattern.search(log_text())
        if match:
            return match
        if not _alive(rt, pid) or rt.clock() >= deadline:
            return None
        rt.sleep(POLL_INTERVAL)


def _wait_failure(tool: str, what: str, timeout: float, rt: Runtime, pid: int) -> ToolError:
    if _alive(rt, pid):
        return ToolError(f"{tool}: no {what} within {timeout:g}s; log tail: {_log_tail()}")
    return ToolError(f"{tool}: Vita3K exited before a {what}; log tail: {_log_tail()}")


def _launch_record() -> Path:
    return settings.state_dir() / "launch.json"


def launch(
    title_id: str,
    frontend: str = "sdl",
    log_level: int | None = None,
    wait_for: str | None = None,
    timeout: float = 30.0,
    rt: Runtime | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Quit any running instance, start the title and optionally wait for a log line from the new run."""
    rt = rt or Runtime()
    report = progress or (lambda message: None)
    validate_title_id("launch", title_id)
    pattern = compile_wait_for("launch", wait_for)
    if frontend not in FRONTENDS:
        raise ToolError(f"launch: frontend must be one of {', '.join(FRONTENDS)}, got {frontend!r}")
    if log_level is not None and not 0 <= log_level <= 6:
        raise ToolError(f"launch: log_level must be 0 to 6, got {log_level}")
    binary = require_binary("launch")
    report("quitting any running instance")
    quit_running(rt, tool="launch")
    reset_log()
    argv = [str(binary), "-w", "--frontend", frontend]
    if log_level is not None:
        argv += ["-l", str(log_level)]
    argv += ["-r", title_id]
    out = settings.state_dir() / "vita3k.out"
    out.parent.mkdir(parents=True, exist_ok=True)
    report(f"starting {title_id}")
    pid = rt.spawn(argv, out)
    result: dict = {"pid": pid, "title_id": title_id, "output": str(out)}
    _launch_record().write_text(
        json.dumps(
            {
                "pid": pid,
                "title_id": title_id,
            }
        )
    )
    if pattern is not None:
        report(f"waiting for {pattern.pattern!r}")
        match = _wait_for_log(pattern, timeout, rt, pid)
        if match is None:
            raise _wait_failure("launch", f"log line matched {pattern.pattern!r}", timeout, rt, pid)
        result["matched"] = match.group(0)
    return result


def status(rt: Runtime | None = None) -> dict:
    rt = rt or Runtime()
    proc = find_running(rt)
    if proc is None:
        return {"running": False}
    result: dict = {"running": True, "pid": proc.pid, "uptime": proc.uptime}
    title_id = None
    try:
        record = json.loads(_launch_record().read_text())
        if record.get("pid") == proc.pid:
            title_id = record.get("title_id")
    except (OSError, ValueError):
        pass
    if title_id is None and (run := RUN_ARGUMENT.search(proc.command)):
        title_id = run[1]
    if title_id is not None:
        result["title_id"] = title_id
        name = next((entry["title"] for entry in titles() if entry["title_id"] == title_id), None)
        if name is not None:
            result["title"] = name
    return result


def install(
    vpk: str | Path,
    run: bool = False,
    timeout: float = 30.0,
    rt: Runtime | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Install a VPK through the CLI, which always boots the app afterwards; quit once the install lands unless run is set."""
    rt = rt or Runtime()
    report = progress or (lambda message: None)
    vpk = Path(vpk).expanduser()
    if not vpk.is_file():
        raise ToolError(f"install: vpk not found at {vpk}")
    binary = require_binary("install")
    report("quitting any running instance")
    quit_running(rt, tool="install")
    reset_log()
    report(f"installing {vpk.name}")
    pid = rt.spawn([str(binary), "-w", "--frontend", "sdl", str(vpk)], settings.state_dir() / "vita3k.out")
    match = _wait_for_log(INSTALLED_PATTERN, timeout, rt, pid)
    if match is None:
        error = _wait_failure("install", "'installed successfully' line", timeout, rt, pid)
        quit_running(rt, tool="install")
        raise error
    if not run:
        quit_running(rt, tool="install")
    return {"installed": True, "title_id": match[1], "running": run}


def delete(title_id: str, timeout: float = 30.0, rt: Runtime | None = None) -> dict:
    """Remove an installed title with the CLI's -d flag, after quitting a running emulator."""
    rt = rt or Runtime()
    validate_title_id("delete", title_id)
    binary = require_binary("delete")
    quit_running(rt, tool="delete")
    out = settings.state_dir() / "delete.out"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with out.open("wb") as sink:
            done = subprocess.run(
                [str(binary), "-w", "-d", title_id],
                stdin=subprocess.DEVNULL,
                stdout=sink,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            )
    except subprocess.TimeoutExpired as error:
        raise ToolError(f"delete: Vita3K did not finish within {timeout:g}s; output in {out}") from error
    if done.returncode != 0:
        raise ToolError(f"delete: Vita3K exited with status {done.returncode}; output in {out}")
    return {"deleted": title_id}


def deploy(
    vpk: str | Path,
    title_id: str,
    wait_for: str | None = None,
    timeout: float = 30.0,
    rt: Runtime | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Install a VPK, then launch the title and wait for a log line, as one step of the build-and-check loop."""
    rt = rt or Runtime()
    validate_title_id("deploy", title_id)
    compile_wait_for("deploy", wait_for)
    installed = install(vpk, timeout=timeout, rt=rt, progress=progress)
    if installed["title_id"] != title_id:
        raise ToolError(f"deploy: {Path(vpk).name} installed {installed['title_id']}, not {title_id}")
    return {**launch(title_id, wait_for=wait_for, timeout=timeout, rt=rt, progress=progress), "installed": True}
