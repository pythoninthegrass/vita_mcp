"""Isolates every test from the developer's VITA* variables, the repo .env file and the real emulator profile."""

import os
import pytest
import sys
from pathlib import Path
from vita_mcp import settings


@pytest.fixture(autouse=True)
def isolated_vita_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for key in [key for key in os.environ if key.startswith("VITA")]:
        monkeypatch.delenv(key)
    monkeypatch.setattr(settings, "env_file", lambda: Path("/nonexistent/.env"))
    monkeypatch.setenv("VITA3K_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("VITA_MCP_STATE", str(tmp_path / "state"))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def forbid_real_process_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    def guard(pid: int, sig: int, *args: object) -> None:
        raise AssertionError(f"test reached os.kill({pid}, {sig}); stub it with monkeypatch.setattr(os, 'kill', ...)")

    monkeypatch.setattr(os, "kill", guard)


@pytest.fixture
def fake_vita3k(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Install tests/fake_vita3k.py as an executable VITA3K_BIN that runs under the test interpreter."""
    here = Path(__file__).resolve().parent
    binary = tmp_path / "bin/Vita3K"
    binary.parent.mkdir()
    binary.write_text(f"#!{sys.executable}\n" + (here / "fake_vita3k.py").read_text())
    binary.chmod(0o755)
    monkeypatch.setenv("VITA3K_BIN", str(binary))
    monkeypatch.setenv("FAKE_SRC", str(here.parent / "src"))
    return binary


@pytest.fixture
def live_runtime(fake_vita3k: Path, tmp_path: Path):
    """A Runtime that really spawns the fake but never signals: kill drops a stop file the fake polls for."""
    from vita_mcp import vita3k

    data = tmp_path / "data"
    spawned: list[int] = []

    def spawn(argv: list[str], out: Path) -> int:
        spawned.append(vita3k.spawn_detached(argv, out))
        return spawned[-1]

    def kill(pid: int, sig: int) -> None:
        (data / f"stop-{pid}").touch()

    yield vita3k.Runtime(spawn=spawn, kill=kill)
    data.mkdir(parents=True, exist_ok=True)
    for pid in spawned:
        (data / f"stop-{pid}").touch()
