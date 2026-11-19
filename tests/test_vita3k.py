import pytest
import re
import signal
from helpers import World, build_sfo, make_vpk, write_installed_title
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import vita3k
from vita_mcp.vita3k import Proc


@pytest.fixture
def binary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "bin/Vita3K"
    path.parent.mkdir()
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    monkeypatch.setenv("VITA3K_BIN", str(path))
    return path


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def world(binary: Path) -> World:
    return World(binary)


def test_parse_sfo_reads_string_entries() -> None:
    assert vita3k.parse_sfo(build_sfo({"TITLE": "VitaSSH", "TITLE_ID": "ROM000069"})) == {
        "TITLE": "VitaSSH",
        "TITLE_ID": "ROM000069",
    }


def test_parse_sfo_rejects_other_data() -> None:
    with pytest.raises(ValueError, match="PSF"):
        vita3k.parse_sfo(b"not a param.sfo")


@pytest.mark.parametrize("title_id", ["ROM000069", "PCSE00001", "VITASHELL"])
def test_validate_title_id_accepts(title_id: str) -> None:
    vita3k.validate_title_id("launch", title_id)


@pytest.mark.parametrize("title_id", ["rom000069", "ROM00006", "ROM0000699", "ROM0000-9", "../../etc", ""])
def test_validate_title_id_rejects(title_id: str) -> None:
    with pytest.raises(ToolError, match=r"^launch: title_id must be 9 uppercase letters or digits"):
        vita3k.validate_title_id("launch", title_id)


def test_host_path_maps_devices_under_fs(data: Path) -> None:
    assert vita3k.host_path("ux0:data/vitasshd/sshd.log") == data / "fs/ux0/data/vitasshd/sshd.log"
    assert vita3k.host_path("ur0:/tai/config.txt") == data / "fs/ur0/tai/config.txt"
    assert vita3k.host_path("ux0:") == data / "fs/ux0"


@pytest.mark.parametrize("vita_path", ["ux0:../../etc/passwd", "ux0:data/../../x", "nodevice", "bogus0:data", ""])
def test_host_path_rejects_escapes_and_unknown_devices(vita_path: str) -> None:
    with pytest.raises(ToolError, match="path"):
        vita3k.host_path(vita_path)


def test_titles_lists_installed_apps_sorted_and_skips_broken(data: Path) -> None:
    write_installed_title(data, "ROM000070", "VitaSSHD")
    write_installed_title(data, "ROM000069", "VitaSSH")
    (data / "fs/ux0/app/NOSFO0001").mkdir(parents=True)
    broken = data / "fs/ux0/app/BROKEN001/sce_sys"
    broken.mkdir(parents=True)
    (broken / "param.sfo").write_bytes(b"junk")
    assert vita3k.titles() == [
        {"title_id": "ROM000069", "title": "VitaSSH", "path": "ux0:app/ROM000069"},
        {"title_id": "ROM000070", "title": "VitaSSHD", "path": "ux0:app/ROM000070"},
    ]


def test_titles_is_empty_without_an_fs(data: Path) -> None:
    assert vita3k.titles() == []


@pytest.mark.parametrize(
    ("etime", "seconds"),
    [("05", 5), ("01:05", 65), ("01:02:03", 3723), ("2-01:02:03", 2 * 86400 + 3723)],
)
def test_parse_etime(etime: str, seconds: int) -> None:
    assert vita3k.parse_etime(etime) == seconds


def test_parse_ps_keeps_pid_uptime_and_command() -> None:
    out = "  12  01:05 /usr/bin/foo -x\n 345 2-00:00:01 /opt/Vita3K -w -r ROM000069\n"
    assert vita3k.parse_ps(out) == [
        Proc(12, 65.0, "/usr/bin/foo -x"),
        Proc(345, 2 * 86400 + 1.0, "/opt/Vita3K -w -r ROM000069"),
    ]


def test_find_running_matches_only_this_binary(world: World, binary: Path) -> None:
    world.procs.append(Proc(1, 1.0, "/usr/bin/other -r ROM000069"))
    assert vita3k.find_running(world.runtime()) is None
    pid = world.add_running("-w", "-r", "ROM000069")
    assert vita3k.find_running(world.runtime()).pid == pid


def test_find_running_matches_an_interpreter_run_script(world: World, binary: Path) -> None:
    world.procs.append(Proc(7, 1.0, f"/venv/bin/python3 {binary} -w"))
    assert vita3k.find_running(world.runtime()).pid == 7


def test_quit_without_a_process_does_nothing(world: World) -> None:
    assert vita3k.quit_running(world.runtime()) == {"quit": False}
    assert world.events == []


def test_quit_sends_sigterm_and_stops_there(world: World) -> None:
    pid = world.add_running("-r", "ROM000069")
    assert vita3k.quit_running(world.runtime(), timeout=10) == {"quit": True, "pids": [pid], "signal": "SIGTERM"}
    assert world.events == ["SIGTERM"]


def test_quit_escalates_to_sigkill_after_the_timeout(binary: Path) -> None:
    world = World(binary, ignore_term=True)
    pid = world.add_running("-r", "ROM000069")
    assert vita3k.quit_running(world.runtime(), timeout=3) == {"quit": True, "pids": [pid], "signal": "SIGKILL"}
    assert world.events == ["SIGTERM", "SIGKILL"]
    assert world.now >= 3


def test_quit_signals_every_matching_process(world: World) -> None:
    pids = [world.add_running("-r", "ROM000069"), world.add_running("-r", "ROM000070")]
    assert vita3k.quit_running(world.runtime()) == {"quit": True, "pids": pids, "signal": "SIGTERM"}
    assert world.events == ["SIGTERM", "SIGTERM"]
    assert world.procs == []


def test_quit_kills_only_the_survivors_of_sigterm(world: World) -> None:
    gone, stuck = world.add_running("-r", "ROM000069"), world.add_running("-r", "ROM000070")
    world.stubborn.add(stuck)
    result = vita3k.quit_running(world.runtime(), timeout=3)
    assert result == {"quit": True, "pids": [gone, stuck], "signal": "SIGKILL"}
    assert world.events == ["SIGTERM", "SIGTERM", "SIGKILL"]


def test_quit_fails_when_a_process_survives_sigkill(world: World) -> None:
    pid = world.add_running("-r", "ROM000069")
    world.stubborn.add(pid)
    world.immortal.add(pid)
    with pytest.raises(ToolError, match=rf"^quit: Vita3K still running after SIGKILL \(pids \[{pid}\]\)"):
        vita3k.quit_running(world.runtime(), timeout=3)


def test_launch_rejects_a_bad_title_id_before_starting_anything(world: World) -> None:
    with pytest.raises(ToolError, match="^launch: title_id"):
        vita3k.launch("bad", rt=world.runtime())
    assert world.events == []


def test_launch_rejects_a_missing_binary_before_starting_anything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA3K_BIN", str(tmp_path / "nope"))
    world = World(tmp_path / "nope")
    with pytest.raises(ToolError, match=r"^launch: Vita3K binary not found at .*VITA3K_BIN"):
        vita3k.launch("ROM000069", rt=world.runtime())
    assert world.events == []


def test_launch_spawns_the_cli_with_the_expected_arguments(world: World, binary: Path) -> None:
    result = vita3k.launch("ROM000069", rt=world.runtime())
    assert world.spawned == [[str(binary), "-w", "--frontend", "sdl", "-r", "ROM000069"]]
    assert result["title_id"] == "ROM000069"
    assert result["pid"] == world.procs[0].pid


def test_launch_passes_frontend_and_log_level(world: World, binary: Path) -> None:
    vita3k.launch("ROM000069", frontend="qt", log_level=2, rt=world.runtime())
    assert world.spawned == [[str(binary), "-w", "--frontend", "qt", "-l", "2", "-r", "ROM000069"]]


def test_a_second_launch_quits_the_first(world: World) -> None:
    first = world.add_running("-w", "-r", "ROM000070")
    vita3k.launch("ROM000069", rt=world.runtime())
    assert world.events == ["SIGTERM", "spawn"]
    assert [p.pid for p in world.procs] != [first]
    assert len(world.procs) == 1


def test_launch_writes_the_record_and_output_path_in_the_state_dir(world: World, tmp_path: Path) -> None:
    result = vita3k.launch("ROM000069", rt=world.runtime())
    assert result["output"] == str(tmp_path / "state/vita3k.out")
    assert (tmp_path / "state/launch.json").is_file()


def test_launch_wait_for_ignores_log_lines_from_before_the_launch(world: World, data: Path) -> None:
    data.mkdir(parents=True)
    (data / "vita3k.log").write_text("Game started: old (ROM000069)\n")
    world.on_spawn = lambda argv: (data / "vita3k.log").open("a").write("Game started: VitaSSH (ROM000069)\n")
    result = vita3k.launch("ROM000069", wait_for=r"Game started: (\w+)", rt=world.runtime())
    assert result["matched"] == "Game started: VitaSSH"


def test_launch_wait_for_survives_a_log_the_new_process_truncates(world: World, data: Path) -> None:
    data.mkdir(parents=True)
    (data / "vita3k.log").write_text("x" * 5000)
    world.on_spawn = lambda argv: (data / "vita3k.log").write_text("Game started: VitaSSH (ROM000069)\n")
    assert vita3k.launch("ROM000069", wait_for="Game started", rt=world.runtime())["matched"] == "Game started"


def test_install_survives_a_log_the_new_process_truncates(world: World, data: Path, tmp_path: Path) -> None:
    data.mkdir(parents=True)
    (data / "vita3k.log").write_text("x" * 5000)
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    world.on_spawn = lambda argv: (data / "vita3k.log").write_text("VitaSSH (App) [ROM000069] installed successfully!\n")
    assert vita3k.install(vpk, rt=world.runtime())["installed"] is True


def test_launch_wait_for_times_out_with_the_log_tail(world: World, data: Path) -> None:
    data.mkdir(parents=True)
    world.on_spawn = lambda argv: (data / "vita3k.log").open("a").write("booting\n")
    with pytest.raises(ToolError, match=r"^launch: no log line matched 'never' within 5s.*booting"):
        vita3k.launch("ROM000069", wait_for="never", timeout=5, rt=world.runtime())


def test_launch_wait_for_rejects_an_invalid_regex_before_starting_anything(world: World) -> None:
    with pytest.raises(ToolError, match="^launch: wait_for is not a valid regex"):
        vita3k.launch("ROM000069", wait_for="(", rt=world.runtime())
    assert world.events == []


def test_launch_reports_progress(world: World) -> None:
    steps: list[str] = []
    vita3k.launch("ROM000069", rt=world.runtime(), progress=steps.append)
    assert steps and all(isinstance(s, str) for s in steps)


def test_status_without_a_process(world: World) -> None:
    assert vita3k.status(world.runtime()) == {"running": False}


def test_status_reports_pid_uptime_and_title_from_the_launch_record(world: World, data: Path) -> None:
    write_installed_title(data, "ROM000069", "VitaSSH")
    vita3k.launch("ROM000069", rt=world.runtime())
    world.procs[0] = Proc(world.procs[0].pid, 42.0, world.procs[0].command)
    assert vita3k.status(world.runtime()) == {
        "running": True,
        "pid": world.procs[0].pid,
        "uptime": 42.0,
        "title_id": "ROM000069",
        "title": "VitaSSH",
    }


def test_status_falls_back_to_the_run_argument_without_a_record(world: World) -> None:
    pid = world.add_running("-w", "-r", "ROM000070", uptime=9.0)
    status = vita3k.status(world.runtime())
    assert (status["pid"], status["title_id"]) == (pid, "ROM000070")


def test_install_rejects_a_missing_vpk_before_starting_anything(world: World, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match=r"^install: vpk not found"):
        vita3k.install(tmp_path / "missing.vpk", rt=world.runtime())
    assert world.events == []


def _log_install(data: Path, world: World, title_id: str = "ROM000069") -> None:
    data.mkdir(parents=True, exist_ok=True)
    world.on_spawn = lambda argv: (data / "vita3k.log").open("a").write(f"VitaSSH (App) [{title_id}] installed successfully!\n")


def test_install_quits_after_the_install_lands(world: World, binary: Path, data: Path, tmp_path: Path) -> None:
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    _log_install(data, world)
    result = vita3k.install(vpk, rt=world.runtime())
    assert world.spawned == [[str(binary), "-w", "--frontend", "sdl", str(vpk)]]
    assert world.events == ["spawn", "SIGTERM"]
    assert result == {"installed": True, "title_id": "ROM000069", "running": False}


def test_install_with_run_leaves_the_app_running(world: World, data: Path, tmp_path: Path) -> None:
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    _log_install(data, world)
    result = vita3k.install(vpk, run=True, rt=world.runtime())
    assert world.events == ["spawn"]
    assert result["running"] is True


def test_install_times_out_when_the_install_never_lands(world: World, data: Path, tmp_path: Path) -> None:
    data.mkdir(parents=True)
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    with pytest.raises(ToolError, match=r"^install: no 'installed successfully' line within"):
        vita3k.install(vpk, timeout=5, rt=world.runtime())
    assert world.events[-1] == "SIGTERM"


def test_delete_rejects_a_bad_title_id_before_starting_anything(world: World) -> None:
    with pytest.raises(ToolError, match="^delete: title_id"):
        vita3k.delete("nope", rt=world.runtime())
    assert world.events == []


def test_deploy_installs_then_launches_and_waits(world: World, data: Path, tmp_path: Path) -> None:
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    data.mkdir(parents=True)

    def on_spawn(argv: list[str]) -> None:
        line = "VitaSSH (App) [ROM000069] installed successfully!" if str(vpk) in argv else "Game started: VitaSSH (ROM000069)"
        (data / "vita3k.log").open("a").write(line + "\n")

    world.on_spawn = on_spawn
    result = vita3k.deploy(vpk, "ROM000069", wait_for="Game started", rt=world.runtime())
    assert world.events == ["spawn", "SIGTERM", "spawn"]
    assert result["installed"] is True
    assert result["matched"] == "Game started"


def test_log_text_reads_the_data_root_log_and_reset_removes_it(data: Path) -> None:
    assert vita3k.log_text() == ""
    data.mkdir(parents=True)
    (data / "vita3k.log").write_text("one\ntwo\n")
    assert vita3k.log_text() == "one\ntwo\n"
    vita3k.reset_log()
    assert vita3k.log_text() == ""
    vita3k.reset_log()
