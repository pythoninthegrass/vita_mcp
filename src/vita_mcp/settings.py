"""Settings read from the environment first, then the repo .env file."""

from decouple import Config, RepositoryEmpty, RepositoryEnv
from pathlib import Path

ENCODING_ENV = "VITA_MCP_ENCODING"
ENCODINGS = ("json", "json-min")
DEFAULT_ENCODING = "json-min"


def env_file() -> Path:
    return Path(__file__).resolve().parents[2] / ".env"


def _config() -> Config:
    path = env_file()
    return Config(RepositoryEnv(str(path)) if path.is_file() else RepositoryEmpty())


def _path(name: str, default: str) -> Path:
    return Path(_config()(name, default=default)).expanduser()


def vita3k_bin() -> Path:
    return _path("VITA3K_BIN", "/Applications/Vita3K.app/Contents/MacOS/Vita3K")


def vita3k_data() -> Path:
    return _path("VITA3K_DATA", "~/Library/Application Support/Vita3K/Vita3K")


def state_dir() -> Path:
    return _path("VITA_MCP_STATE", "~/.local/state/vita_mcp")


def ssh_port() -> int:
    return _config()("VITA_MCP_SSH_PORT", default=2222, cast=int)


def encoding() -> str:
    return _config()(ENCODING_ENV, default=DEFAULT_ENCODING)
