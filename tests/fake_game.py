"""A stand-in for the game's harness loop: it answers the on-disk queue from inside an injected sleep, so no emulator or thread runs."""

import json
import os
from collections.abc import Callable
from pathlib import Path
from vita_mcp import harness

FOLDERS = ("commands", "processing", "done", "rejected", "results")
OFFLINE_APP = "megabonk-vita-offline"


def make_profile(tmp_path: Path, app: str = OFFLINE_APP, title_id: str = "MBVK00009") -> Path:
    """Build control/portable with the marker, an installed title, the harness folders and a progress file; returns the queue root."""
    from helpers import write_installed_title

    data = tmp_path / "control/portable"
    binary = tmp_path / "control/Vita3K.app/Contents/MacOS/Vita3K"
    binary.parent.mkdir(parents=True)
    binary.write_text("")
    (data / harness.MARKER).parent.mkdir(parents=True, exist_ok=True)
    (data / harness.MARKER).write_text("")
    write_installed_title(data, title_id, "Megabonk Offline Preview")
    root = data / "fs/ux0/data" / app / "harness"
    for folder in FOLDERS:
        (root / folder).mkdir(parents=True)
    (root.parent / "progress").write_bytes(b"source save slot")
    return root


def snapshot(path: Path) -> dict[str, tuple[int, int]]:
    """Every file under path with its size and mtime, to prove a tree was not touched."""
    return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(path.rglob("*")) if p.is_file()}


class FakeGame:
    def __init__(self, root: Path, answer_after: int = 1) -> None:
        self.root = root
        self.now = 0.0
        self.sleeps = 0
        self.answer_after = answer_after
        self.pick_up = True
        self.seen: list[dict] = []
        self.answers: dict[str, dict | Callable[[dict], dict]] = {}
        self.raw: dict[str, bytes] = {}
        self.silent: set[str] = set()

    def timing(self) -> harness.Timing:
        return harness.Timing(clock=lambda: self.now, sleep=self.sleep)

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.sleeps += 1
        if self.sleeps >= self.answer_after and self.pick_up:
            self.step()

    def respond(self, command: dict) -> dict:
        verb = command["command"]
        answer = self.answers.get(verb)
        if callable(answer):
            return answer(command)
        return answer or {"command": verb, "ok": True, "result": {"assisted": False}}

    def step(self) -> None:
        for path in sorted((self.root / "commands").glob("*.json")):
            processing = self.root / "processing" / path.name
            os.rename(path, processing)
            command = json.loads(processing.read_text())
            self.seen.append(command)
            verb = command["command"]
            if verb in self.silent:
                continue
            envelope = self.respond(command)
            text = self.raw.get(verb) or json.dumps(envelope, separators=(",", ":")).encode()
            pending = self.root / "results" / (path.name + ".tmp")
            pending.write_bytes(text)
            os.rename(pending, self.root / "results" / path.name)
            os.rename(processing, self.root / ("done" if envelope.get("ok") else "rejected") / path.name)
