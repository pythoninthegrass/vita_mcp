"""Builders and fakes shared by the lifecycle tests."""

import signal
import struct
import zipfile
from collections.abc import Callable
from pathlib import Path
from vita_mcp.vita3k import Proc, Runtime


def build_sfo(entries: dict[str, str]) -> bytes:
    """Build a minimal PSF (param.sfo) holding UTF-8 string entries, sorted by key as the format requires."""
    keys = sorted(entries)
    key_table = b""
    index = b""
    data_table = b""
    for key in keys:
        value = entries[key].encode() + b"\0"
        max_len = (len(value) + 3) // 4 * 4
        index += struct.pack("<HHIII", len(key_table), 0x0204, len(value), max_len, len(data_table))
        key_table += key.encode() + b"\0"
        data_table += value.ljust(max_len, b"\0")
    key_start = 20 + len(index)
    data_start = key_start + len(key_table)
    header = struct.pack("<4sIIII", b"\0PSF", 0x101, key_start, data_start, len(keys))
    return header + index + key_table + data_table


def write_installed_title(data: Path, title_id: str, title: str) -> Path:
    sfo = data / "fs/ux0/app" / title_id / "sce_sys/param.sfo"
    sfo.parent.mkdir(parents=True, exist_ok=True)
    sfo.write_bytes(build_sfo({"TITLE": title, "TITLE_ID": title_id}))
    return sfo.parent.parent


def make_vpk(path: Path, title_id: str, title: str) -> Path:
    with zipfile.ZipFile(path, "w") as vpk:
        vpk.writestr("sce_sys/param.sfo", build_sfo({"TITLE": title, "TITLE_ID": title_id}))
        vpk.writestr("eboot.bin", b"\x7fELF")
    return path


class World:
    """An in-memory process table behind a Runtime: no real process is started or signaled, and sleeping advances the clock."""

    def __init__(self, binary: Path, ignore_term: bool = False) -> None:
        self.binary = binary
        self.ignore_term = ignore_term
        self.stubborn: set[int] = set()
        self.immortal: set[int] = set()
        self.now = 0.0
        self.procs: list[Proc] = []
        self.spawned: list[list[str]] = []
        self.events: list[str] = []
        self.next_pid = 100
        self.on_spawn: Callable[[list[str]], None] = lambda argv: None

    def add_running(self, *args: str, uptime: float = 5.0) -> int:
        self.next_pid += 1
        self.procs.append(Proc(self.next_pid, uptime, " ".join([str(self.binary), *args])))
        return self.next_pid

    def _spawn(self, argv: list[str], out: Path) -> int:
        self.spawned.append(argv)
        self.events.append("spawn")
        pid = self.add_running(*argv[1:], uptime=0.0)
        self.on_spawn(argv)
        return pid

    def _kill(self, pid: int, sig: int) -> None:
        self.events.append(signal.Signals(sig).name)
        ignored = (sig == signal.SIGTERM and (self.ignore_term or pid in self.stubborn)) or (
            sig == signal.SIGKILL and pid in self.immortal
        )
        if not ignored:
            self.procs = [p for p in self.procs if p.pid != pid]

    def _sleep(self, seconds: float) -> None:
        self.now += seconds

    def runtime(self) -> Runtime:
        return Runtime(
            clock=lambda: self.now,
            sleep=self._sleep,
            processes=lambda: list(self.procs),
            kill=self._kill,
            spawn=self._spawn,
        )
