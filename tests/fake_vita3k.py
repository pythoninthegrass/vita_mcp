"""Stand-in for the Vita3K binary: parses the real flags, writes vita3k.log, installs VPKs into fs/ux0/app and runs until a stop file appears."""

import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, os.environ["FAKE_SRC"])
from vita_mcp.vita3k import parse_sfo  # noqa: E402

VALUE_FLAGS = {"--frontend", "-l", "-r", "-d", "-c", "--firmware"}
LIFETIME = 60.0

data = Path(os.environ["VITA3K_DATA"])
log = data / "vita3k.log"
data.mkdir(parents=True, exist_ok=True)
log.write_text("")  # the real Vita3K truncates vita3k.log on every start


def say(line: str) -> None:
    with log.open("a") as handle:
        handle.write(line + "\n")


def parse(argv: list[str]) -> tuple[dict[str, str], str | None]:
    values: dict[str, str] = {}
    content = None
    it = iter(argv)
    for arg in it:
        if arg in VALUE_FLAGS:
            values[arg] = next(it)
        elif not arg.startswith("-"):
            content = arg
    return values, content


def title_of(title_id: str) -> str:
    sfo = data / "fs/ux0/app" / title_id / "sce_sys/param.sfo"
    return parse_sfo(sfo.read_bytes())["TITLE"]


values, content = parse(sys.argv[1:])
say(f"fake Vita3K argv: {' '.join(sys.argv[1:])}")
run_id = values.get("-r")

if "-d" in values:
    shutil.rmtree(data / "fs/ux0/app" / values["-d"], ignore_errors=True)
    say(f"Title deleted: {values['-d']}")
    sys.exit(0)

if content:
    with zipfile.ZipFile(content) as vpk:
        run_id = parse_sfo(vpk.read("sce_sys/param.sfo"))["TITLE_ID"]
        vpk.extractall(data / "fs/ux0/app" / run_id)
    say(f"{title_of(run_id)} (App) [{run_id}] installed successfully!")

if not run_id or not (data / "fs/ux0/app" / run_id).is_dir():
    say(f"error: title {run_id} is not installed")
    sys.exit(1)

say(f"Game started: {title_of(run_id)} ({run_id})")
stop = data / f"stop-{os.getpid()}"
deadline = time.monotonic() + LIFETIME
while not stop.exists() and time.monotonic() < deadline:
    time.sleep(0.05)
say("Game stopped")
