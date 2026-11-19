import pytest
from pathlib import Path
from vita_mcp import settings


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("VITA3K_DATA", "VITA_MCP_STATE"):
        monkeypatch.delenv(key)
    assert settings.vita3k_bin() == Path("/Applications/Vita3K.app/Contents/MacOS/Vita3K")
    assert settings.vita3k_data() == Path.home() / "Library/Application Support/Vita3K/Vita3K"
    assert settings.ssh_port() == 2222
    assert settings.state_dir() == Path.home() / ".local/state/vita_mcp"
    assert settings.encoding() == "json-min"


def test_env_overrides_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA3K_BIN", "/opt/vita3k")
    monkeypatch.setenv("VITA_MCP_SSH_PORT", "2200")
    monkeypatch.setenv("VITA_MCP_ENCODING", "json")
    assert settings.vita3k_bin() == Path("/opt/vita3k")
    assert settings.ssh_port() == 2200
    assert settings.encoding() == "json"


def test_dotenv_overrides_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("VITA3K_BIN=/from/dotenv\nVITA_MCP_SSH_PORT=2300\n")
    monkeypatch.setattr(settings, "env_file", lambda: dotenv)
    assert settings.vita3k_bin() == Path("/from/dotenv")
    assert settings.ssh_port() == 2300


def test_env_beats_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("VITA3K_BIN=/from/dotenv\n")
    monkeypatch.setattr(settings, "env_file", lambda: dotenv)
    monkeypatch.setenv("VITA3K_BIN", "/from/env")
    assert settings.vita3k_bin() == Path("/from/env")


def test_tilde_is_expanded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA3K_DATA", "~/somewhere")
    assert settings.vita3k_data() == Path.home() / "somewhere"
