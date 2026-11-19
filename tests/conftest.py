"""Isolates every test from the developer's VITA* variables, the repo .env file and the real emulator profile."""

import os
import pytest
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
