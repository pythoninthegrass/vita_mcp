"""Typed access to the game's debug command queue inside the dedicated Vita3K portable profile; see docs/harness.md."""

import itertools
import json
import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import settings

MARKER = ".vita-mcp-harness"
MAX_COMMAND_BYTES = 512
APPS = {"offline": ("MBVK00009", "megabonk-vita-offline"), "forest": ("MBVK00008", "megabonk-forest")}
FOLDERS = ("commands", "processing", "done", "rejected", "results")
POLL_SECONDS = 0.05
SETTLE_SECONDS = 1.0
MAX_SEED = 2**32 - 1
SEQUENCE = itertools.count()


@dataclass
class Timing:
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep


TIMING = Timing()


def profile() -> Path:
    """The data root of the dedicated harness profile, or a ToolError; every harness tool writes into it."""
    data, binary = settings.vita3k_data(), settings.vita3k_bin()

    def refuse(reason: str) -> ToolError:
        return ToolError(f"harness tools only run against the dedicated harness profile: {reason} (see docs/harness.md)")

    if data.is_symlink() or not data.is_dir():
        raise refuse(f"VITA3K_DATA {data} must be a real directory, not a symlink or a missing path")
    if data.name != "portable":
        raise refuse(f"VITA3K_DATA must be named portable (the patched Vita3K's portable/ folder), got {data.name!r}")
    if data.resolve().parent not in binary.resolve().parents:
        raise refuse("VITA3K_BIN must be the patched Vita3K that sits beside the portable/ folder")
    if not (data / MARKER).is_file():
        raise refuse(f"create the marker file {MARKER} in the profile to opt it in")
    return data


def queue_root(data: Path, variant: str | None, running_title: Callable[[], str | None]) -> Path:
    if variant is None:
        running = running_title()
        variant = next((name for name, (title_id, _) in APPS.items() if title_id == running), None)
        if variant is None:
            raise ToolError("no harness-capable title is running; pass variant (offline or forest)")
    if variant not in APPS:
        raise ToolError(f"variant must be one of {', '.join(APPS)}, got {variant!r}")
    title_id, app = APPS[variant]
    if not (data / "fs/ux0/app" / title_id / "sce_sys/param.sfo").is_file():
        raise ToolError(
            f"{title_id} is not installed in the harness profile; install the {variant} VPK built with COMBAT_HARNESS=ON"
        )
    root = data / "fs/ux0/data" / app / "harness"
    if not all((root / folder).is_dir() for folder in ("commands", "results")):
        raise ToolError(
            f"no harness folder at {root}: the {variant} build has no harness (build it with COMBAT_HARNESS=ON) or the game has not started yet"
        )
    if not root.resolve().is_relative_to(data.resolve()):
        raise ToolError(f"the harness folder {root} resolves outside the profile")
    return root


def encode(payload: dict[str, object]) -> bytes:
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
    if len(data) > MAX_COMMAND_BYTES:
        raise ToolError(f"{payload['command']}: the command is {len(data)} bytes but the game reads at most {MAX_COMMAND_BYTES}")
    return data


def unique_name(root: Path, verb: str) -> str:
    while True:
        name = f"{time.time_ns():020d}-{os.getpid()}-{next(SEQUENCE)}-{verb}.json"
        if not any((root / folder / name).exists() for folder in FOLDERS):
            return name


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def build_state() -> dict[str, object]:
    return {"command": "state"}


def build_teleport(position: list[float] | None, cell: list[int] | None) -> dict[str, object]:
    if (position is None) == (cell is None):
        raise ToolError("teleport: give exactly one of position or cell")
    if position is not None:
        if len(position) == 3:
            raise ToolError("teleport: the Vita preview is planar and has no height; give position as [x, z]")
        if len(position) != 2:
            raise ToolError("teleport: position needs two numbers [x, z]")
        if not all(_is_number(value) for value in position):
            raise ToolError("teleport: position values must be finite numbers")
        return {"command": "teleport", "position": list(position)}
    if cell is None or len(cell) != 2 or not all(_is_int(value) for value in cell):
        raise ToolError("teleport: cell needs two integers [cx, cz]")
    return {"command": "teleport", "cell": list(cell)}


def build_invulnerable(on: bool) -> dict[str, object]:
    return {"command": "invulnerable" if on else "vulnerable"}


def build_spawns(on: bool) -> dict[str, object]:
    return {"command": "spawns", "enabled": on}


KILL_TARGETS = ("nearest", "all", "bosses")


def build_kill_enemies(target: str) -> dict[str, object]:
    if target not in KILL_TARGETS:
        raise ToolError(f"kill_enemies: target must be one of {', '.join(KILL_TARGETS)}")
    return {"command": "kill-enemies", "target": target}


def build_interact(type: str | None, max_distance: float | None, force: bool) -> dict[str, object]:
    if force:
        raise ToolError("interact: force is not supported on the Vita preview, which never skips the game's interaction rules")
    payload: dict[str, object] = {"command": "interact"}
    if type is not None:
        if not type.strip():
            raise ToolError("interact: type must not be empty; omit it to accept the one interactable on offer")
        payload["type"] = type
    if max_distance is not None:
        if not _is_number(max_distance) or max_distance <= 0:
            raise ToolError("interact: max_distance must be a positive number (sent as maxDistance)")
        payload["maxDistance"] = max_distance
    return payload


def build_dismiss_levelup(choice: int) -> dict[str, object]:
    if not _is_int(choice) or choice < 0:
        raise ToolError("dismiss_levelup: choice must be a non-negative integer")
    return {"command": "dismiss-levelup", "choice": choice}


def build_load(
    character: str | None,
    tier: int | None,
    stage: int | None,
    seed: int | None,
    level: str | None,
    map: int | None,
    unseeded: bool,
) -> dict[str, object]:
    if level is not None:
        raise ToolError("load: level is a PC level file; the Vita preview takes character, tier and stage instead")
    if map is not None:
        raise ToolError("load: map is a PC eMap value; the Vita preview has one Forest map")
    if unseeded:
        raise ToolError("load: unseeded is not needed on the Vita preview; omit seed and it picks a clock-derived one")
    payload: dict[str, object] = {"command": "load-level"}
    if character is not None:
        if not character.strip():
            raise ToolError("load: character must not be empty")
        payload["character"] = character
    if tier is not None:
        if not _is_int(tier) or not 0 <= tier <= 2:
            raise ToolError("load: tier must be an integer from 0 to 2")
        payload["tier"] = tier
    if stage is not None:
        if not _is_int(stage) or not 0 <= stage <= (tier if tier is not None else 2):
            raise ToolError("load: stage must be an integer from 0 up to the tier (sent as stageIndex)")
        payload["stageIndex"] = stage
    if seed is not None:
        if not _is_int(seed) or not 0 <= seed <= MAX_SEED:
            raise ToolError(f"load: seed must be an integer from 0 to {MAX_SEED}")
        payload["seed"] = seed
    return payload


def _read(path: Path, verb: str) -> tuple[dict | None, str | None]:
    """The parsed envelope, or (None, reason) while the file is absent or unreadable JSON; a wrong shape raises."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None
    try:
        envelope = json.loads(raw)
    except ValueError as error:
        return None, f"not valid JSON ({error})"
    ok = envelope.get("ok") if isinstance(envelope, dict) else None
    well_formed = (
        isinstance(envelope, dict)
        and envelope.get("command") == verb
        and isinstance(ok, bool)
        and (isinstance(envelope.get("result"), dict) if ok else isinstance(envelope.get("error"), str))
    )
    if not well_formed:
        raise ToolError(f"{verb}: malformed result {path}: expected command, ok and result or error, got {raw[:80]!r}")
    return envelope, None


def _remove(root: Path, name: str, folders: tuple[str, ...]) -> None:
    for folder in folders:
        (root / folder / name).unlink(missing_ok=True)


def send(root: Path, payload: dict[str, object], timeout: float, timing: Timing | None = None) -> dict:
    """Queue one command, wait for its result and return the game's envelope; the tool's own files are removed afterwards."""
    timing = timing or TIMING
    verb = str(payload["command"])
    data = encode(payload)
    name = unique_name(root, verb)
    staging = root / "commands" / (name[: -len(".json")] + ".tmp")
    with staging.open("xb") as handle:
        handle.write(data)
    os.rename(staging, root / "commands" / name)
    result = root / "results" / name
    deadline = timing.clock() + timeout
    try:
        envelope, problem = _read(result, verb)
        while envelope is None:
            if timing.clock() >= deadline:
                raise _timeout(root, name, verb, timeout, result, problem)
            timing.sleep(POLL_SECONDS)
            envelope, problem = _read(result, verb)
        settle = timing.clock() + SETTLE_SECONDS
        while (root / "processing" / name).exists() and timing.clock() < settle:
            timing.sleep(POLL_SECONDS)
    except BaseException:
        _remove(root, name, ("commands", "results", "done", "rejected"))
        raise
    _remove(root, name, ("commands", "results", "done", "rejected"))
    if not envelope["ok"]:
        raise ToolError(f"{verb}: {envelope['error']}")
    return envelope


def _timeout(root: Path, name: str, verb: str, timeout: float, result: Path, problem: str | None) -> ToolError:
    if problem is not None:
        return ToolError(f"{verb}: malformed result {result}: {problem}")
    if (root / "commands" / name).exists():
        return ToolError(
            f"{verb}: no answer in {timeout:.1f} s: the command was never picked up and has been withdrawn; "
            "is a COMBAT_HARNESS build running in this profile?"
        )
    return ToolError(f"{verb}: picked up by the game but no result in {timeout:.1f} s; the game may have stalled")


def run(
    payload: dict[str, object], variant: str | None, timeout: float, mutating: bool, running_title: Callable[[], str | None]
) -> dict[str, object]:
    """Send a command to the dedicated profile and wrap the game's result with the tool-level assisted marker."""
    if not 0 < timeout <= 120:
        raise ToolError("timeout must be above 0 and at most 120 seconds")
    root = queue_root(profile(), variant, running_title)
    envelope = send(root, payload, timeout)
    result = envelope["result"]
    reported = result.get("assisted")
    assisted = True if mutating else (reported if isinstance(reported, bool) else None)
    return {"command": envelope["command"], "ok": True, "result": result, "assisted": assisted}
