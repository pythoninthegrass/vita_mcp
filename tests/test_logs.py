import json
import pytest
from helpers import World, write_installed_title
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import logs, server, vita3k


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def vita3k_log(data: Path) -> Path:
    path = data / "vita3k.log"
    path.parent.mkdir(parents=True)
    return path


@pytest.fixture
def sshd_log(data: Path) -> Path:
    path = data / "fs/ux0/data/vitasshd/sshd.log"
    path.parent.mkdir(parents=True)
    return path


def record_launch(tmp_path: Path, sshd: dict | None = None) -> None:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    (state / "launch.json").write_text(json.dumps({"pid": 1, "title_id": "ROM000070", "offsets": {"sshd": sshd}} if sshd else {}))


def test_tail_returns_the_last_max_lines(vita3k_log: Path) -> None:
    vita3k_log.write_text("".join(f"line {n}\n" for n in range(1, 11)))
    result = logs.tail("vita3k", max_lines=3)
    assert result["lines"] == ["line 8", "line 9", "line 10"]
    assert result["path"] == str(vita3k_log)


def test_tail_filters_by_pattern_before_limiting(vita3k_log: Path) -> None:
    vita3k_log.write_text("ssh ok 1\nnoise\nssh ok 2\nnoise\nssh ok 3\nnoise\n")
    assert logs.tail("vita3k", pattern=r"ssh ok", max_lines=2)["lines"] == ["ssh ok 2", "ssh ok 3"]


def test_tail_without_a_launch_record_reads_the_whole_file(sshd_log: Path) -> None:
    sshd_log.write_text("a\nb\n")
    assert logs.tail("sshd")["lines"] == ["a", "b"]


def test_tail_since_launch_skips_lines_before_the_recorded_offset(tmp_path: Path, sshd_log: Path) -> None:
    sshd_log.write_text("old 1\nold 2\n")
    record_launch(tmp_path, {"offset": sshd_log.stat().st_size, "inode": sshd_log.stat().st_ino})
    with sshd_log.open("a") as handle:
        handle.write("new 1\n")
    assert logs.tail("sshd")["lines"] == ["new 1"]
    assert logs.tail("sshd", since_launch=False)["lines"] == ["old 1", "old 2", "new 1"]


def test_tail_reads_from_the_start_after_the_log_is_truncated(tmp_path: Path, sshd_log: Path) -> None:
    sshd_log.write_text("old 1\nold 2\nold 3\n")
    record_launch(tmp_path, {"offset": sshd_log.stat().st_size, "inode": sshd_log.stat().st_ino})
    sshd_log.write_text("fresh\n")
    assert logs.tail("sshd")["lines"] == ["fresh"]


def test_tail_reads_from_the_start_after_the_log_is_rotated(tmp_path: Path, sshd_log: Path) -> None:
    sshd_log.write_text("old 1\n")
    record_launch(tmp_path, {"offset": 3, "inode": sshd_log.stat().st_ino})
    sshd_log.rename(sshd_log.with_suffix(".log.1"))
    sshd_log.write_text("rotated in, longer than the recorded offset\n")
    assert logs.tail("sshd")["lines"] == ["rotated in, longer than the recorded offset"]


def test_tail_stdout_reads_the_child_output_in_the_state_dir(tmp_path: Path) -> None:
    out = tmp_path / "state/vita3k.out"
    out.parent.mkdir()
    out.write_text("child says hi\n")
    result = logs.tail("stdout")
    assert result == {"source": "stdout", "path": str(out), "lines": ["child says hi"]}


def test_tail_of_a_missing_file_returns_no_lines(tmp_path: Path) -> None:
    assert logs.tail("vita3k")["lines"] == []


def test_tail_of_an_unreadable_file_returns_no_lines(vita3k_log: Path) -> None:
    vita3k_log.write_text("secret\n")
    vita3k_log.chmod(0)
    try:
        assert logs.tail("vita3k")["lines"] == []
    finally:
        vita3k_log.chmod(0o644)


def test_tail_replaces_undecodable_bytes(vita3k_log: Path) -> None:
    vita3k_log.write_bytes(b"ok \xff\xfe\n")
    assert logs.tail("vita3k")["lines"] == ["ok ��"]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"pattern": "("}, "pattern is not a valid regex"),
        ({"source": "syslog"}, "source must be one of vita3k, stdout, sshd"),
        ({"max_lines": 0}, "max_lines must be at least 1"),
    ],
)
def test_tail_rejects_bad_arguments_before_reading_any_file(monkeypatch: pytest.MonkeyPatch, kwargs: dict, message: str) -> None:
    def forbidden(*args: object, **kw: object) -> None:
        raise AssertionError("a file was read")

    monkeypatch.setattr(logs, "read_lines", forbidden)
    with pytest.raises(ToolError, match=message):
        logs.tail(**kwargs)


async def test_wait_returns_the_first_matching_line(vita3k_log: Path) -> None:
    vita3k_log.write_text("boot\nsshd listening on 2222\n")
    result = await logs.wait("vita3k", r"listening on (\d+)", timeout=1)
    assert result["matched"] == "sshd listening on 2222"


async def test_wait_sees_a_line_written_while_polling(vita3k_log: Path) -> None:
    import anyio

    vita3k_log.write_text("boot\n")

    async def write_later() -> None:
        await anyio.sleep(0.15)
        with vita3k_log.open("a") as handle:
            handle.write("ready\n")

    async with anyio.create_task_group() as group:
        group.start_soon(write_later)
        result = await logs.wait("vita3k", "ready", timeout=2, interval=0.05)
    assert result["matched"] == "ready"


async def test_wait_ignores_matching_lines_from_before_the_launch(tmp_path: Path, sshd_log: Path) -> None:
    sshd_log.write_text("ready\n")
    record_launch(tmp_path, {"offset": sshd_log.stat().st_size, "inode": sshd_log.stat().st_ino})
    with pytest.raises(ToolError, match="log_wait: no line matching 'ready'"):
        await logs.wait("sshd", "ready", timeout=0.2, interval=0.05)


async def test_wait_timeout_names_the_timeout_and_the_log_path(vita3k_log: Path) -> None:
    vita3k_log.write_text("nothing useful\n")
    with pytest.raises(ToolError) as caught:
        await logs.wait("vita3k", "never", timeout=0.2, interval=0.05)
    assert f"within 0.2s in {vita3k_log}" in str(caught.value)


async def test_wait_rejects_a_bad_regex_before_reading_any_file(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kw: object) -> None:
        raise AssertionError("a file was read")

    monkeypatch.setattr(logs, "read_lines", forbidden)
    with pytest.raises(ToolError, match="pattern is not a valid regex"):
        await logs.wait("vita3k", "(", timeout=1)


def test_launch_records_the_sshd_log_offset(tmp_path: Path, data: Path, sshd_log: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "bin/Vita3K"
    binary.parent.mkdir()
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    monkeypatch.setenv("VITA3K_BIN", str(binary))
    sshd_log.write_text("from an earlier run\n")
    write_installed_title(data, "ROM000070", "vitasshd")
    vita3k.launch("ROM000070", rt=World(binary).runtime())
    with sshd_log.open("a") as handle:
        handle.write("from this run\n")
    assert logs.tail("sshd")["lines"] == ["from this run"]


async def test_log_tools_through_the_client_after_a_launch(live_runtime, monkeypatch: pytest.MonkeyPatch, data: Path) -> None:
    monkeypatch.setattr(server, "RUNTIME", live_runtime)
    write_installed_title(data, "ROM000069", "VitaSSH")
    async with Client(server.mcp) as client:
        launched = await client.call_tool("launch", {"title_id": "ROM000069", "wait_for": "Game started"})
        assert not launched.is_error, launched.content[0].text
        tail = json.loads((await client.call_tool("log_tail", {"pattern": "Game started"})).content[0].text)
        assert tail["lines"] == ["Game started: VitaSSH (ROM000069)"]
        waited = json.loads(
            (await client.call_tool("log_wait", {"source": "vita3k", "pattern": "Game started", "timeout": 2})).content[0].text
        )
        assert waited["matched"] == "Game started: VitaSSH (ROM000069)"
        bad = await client.call_tool("log_tail", {"pattern": "("})
        assert bad.is_error
        assert "pattern is not a valid regex" in bad.content[0].text
