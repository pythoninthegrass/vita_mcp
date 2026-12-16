import itertools
import json
import os
import pytest
import shutil
from fake_game import FOLDERS, OFFLINE_APP, FakeGame, make_profile, snapshot
from helpers import World, write_installed_title
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import harness, server, settings

PC_ONLY = {"dismiss_offers", "kill", "damage", "editor", "perf"}
MUTATING = {
    "teleport": {"position": [3.5, -2]},
    "invulnerable": {"on": True},
    "spawns": {"on": False},
    "kill_enemies": {"target": "all"},
    "interact": {"type": "shrine", "max_distance": 4.5},
    "dismiss_levelup": {"choice": 1},
    "load": {"character": "Fox", "tier": 1, "stage": 1, "seed": 7},
}


def text(result) -> str:
    return result.content[0].text


def body(result) -> dict:
    assert not result.is_error, text(result)
    return json.loads(text(result))


@pytest.fixture
def profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_profile(tmp_path)
    monkeypatch.setenv("VITA3K_DATA", str(tmp_path / "control/portable"))
    monkeypatch.setenv("VITA3K_BIN", str(tmp_path / "control/Vita3K.app/Contents/MacOS/Vita3K"))
    return root


@pytest.fixture
def game(profile: Path, monkeypatch: pytest.MonkeyPatch) -> FakeGame:
    fake = FakeGame(profile)
    monkeypatch.setattr(harness, "TIMING", fake.timing())
    return fake


def queued(root: Path) -> list[str]:
    return [p.name for folder in FOLDERS for p in (root / folder).iterdir()]


def test_builders_encode_the_game_command_names() -> None:
    assert harness.build_state() == {"command": "state"}
    assert harness.build_teleport([1.5, -2], None) == {"command": "teleport", "position": [1.5, -2]}
    assert harness.build_teleport(None, [3, 4]) == {"command": "teleport", "cell": [3, 4]}
    assert harness.build_invulnerable(True) == {"command": "invulnerable"}
    assert harness.build_invulnerable(False) == {"command": "vulnerable"}
    assert harness.build_spawns(False) == {"command": "spawns", "enabled": False}
    assert harness.build_kill_enemies("bosses") == {"command": "kill-enemies", "target": "bosses"}
    assert harness.build_interact("shrine", 4.5, False) == {"command": "interact", "type": "shrine", "maxDistance": 4.5}
    assert harness.build_interact(None, None, False) == {"command": "interact"}
    assert harness.build_dismiss_levelup(2) == {"command": "dismiss-levelup", "choice": 2}
    assert harness.build_load("Fox", 1, 1, 7, None, None, False) == {
        "command": "load-level",
        "character": "Fox",
        "tier": 1,
        "stageIndex": 1,
        "seed": 7,
    }
    assert harness.build_load(None, None, None, None, None, None, False) == {"command": "load-level"}


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: harness.build_teleport(None, None), "exactly one"),
        (lambda: harness.build_teleport([1, 2], [1, 2]), "exactly one"),
        (lambda: harness.build_teleport([1, 2, 3], None), "no height"),
        (lambda: harness.build_teleport([1, float("nan")], None), "finite"),
        (lambda: harness.build_teleport(None, [1.5, 2]), "integers"),
        (lambda: harness.build_teleport(None, [1]), "two integers"),
        (lambda: harness.build_kill_enemies("everything"), "nearest, all, bosses"),
        (lambda: harness.build_interact("shrine", None, True), "force"),
        (lambda: harness.build_interact("shrine", 0, False), "maxDistance"),
        (lambda: harness.build_interact("", None, False), "type"),
        (lambda: harness.build_dismiss_levelup(-1), "choice"),
        (lambda: harness.build_load(None, 3, None, None, None, None, False), "tier"),
        (lambda: harness.build_load(None, 1, 2, None, None, None, False), "stage"),
        (lambda: harness.build_load(None, None, None, -1, None, None, False), "seed"),
        (lambda: harness.build_load(None, None, None, 2**32, None, None, False), "seed"),
        (lambda: harness.build_load(None, None, None, None, "levels/x.json", None, False), "level"),
        (lambda: harness.build_load(None, None, None, None, None, 64, False), "map"),
        (lambda: harness.build_load(None, None, None, None, None, None, True), "unseeded"),
    ],
)
def test_arguments_the_preview_cannot_honor_are_refused_with_the_reason(build, message: str) -> None:
    with pytest.raises(ToolError, match=message):
        build()


def test_every_tool_payload_fits_the_512_byte_limit() -> None:
    longest = [
        harness.build_teleport([-123456789.123456, -123456789.123456], None),
        harness.build_interact("final-arena", 123456789.123456, False),
        harness.build_load("CL4NK", 2, 2, 2**32 - 1, None, None, False),
        harness.build_kill_enemies("bosses"),
    ]
    for payload in longest:
        assert len(harness.encode(payload)) <= harness.MAX_COMMAND_BYTES
    with pytest.raises(ToolError, match="512"):
        harness.encode(harness.build_interact("x" * 600, None, False))
    with pytest.raises(ToolError, match="512"):
        harness.encode(harness.build_load("x" * 600, None, None, None, None, None, False))


def test_the_command_is_written_as_tmp_then_renamed(game: FakeGame, monkeypatch: pytest.MonkeyPatch) -> None:
    renames: list[tuple[str, str, dict]] = []
    real = os.rename

    def spy(src, dst, *args, **kwargs):
        if str(dst).endswith(".json") and "commands" in str(dst):
            renames.append((str(src), str(dst), json.loads(Path(src).read_text())))
        real(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "rename", spy)
    harness.send(game.root, {"command": "state"}, 5)
    (src, dst, content), *_ = renames
    assert src.endswith(".tmp") and dst.endswith("-state.json") and src[:-4] == dst[:-5]
    assert content == {"command": "state"}


def test_send_waits_for_the_result_and_returns_the_envelope(game: FakeGame) -> None:
    game.answer_after = 4
    game.answers["state"] = {"command": "state", "ok": True, "result": {"screen": "run", "assisted": False}}
    envelope = harness.send(game.root, {"command": "state"}, 5)
    assert envelope["result"] == {"screen": "run", "assisted": False}
    assert game.sleeps == 4


def test_send_cleans_up_its_own_files_only(game: FakeGame) -> None:
    other = game.root / "results/other.json"
    other.write_text("{}")
    harness.send(game.root, {"command": "state"}, 5)
    assert queued(game.root) == ["other.json"]
    assert (game.root.parent / "progress").read_bytes() == b"source save slot"


def test_a_rejected_command_cleans_up_and_raises_the_game_error(game: FakeGame) -> None:
    game.answers["teleport"] = {"command": "teleport", "ok": False, "error": "position is outside the map"}
    with pytest.raises(ToolError, match="teleport: position is outside the map"):
        harness.send(game.root, {"command": "teleport", "position": [9999, 9999]}, 5)
    assert queued(game.root) == []


def test_a_game_that_never_answers_times_out_and_withdraws_the_command(game: FakeGame) -> None:
    game.pick_up = False
    with pytest.raises(ToolError, match=r"no answer in 2\.0 s.*never picked up"):
        harness.send(game.root, {"command": "state"}, 2)
    assert queued(game.root) == []
    assert game.now >= 2


def test_a_picked_up_command_without_a_result_is_reported_as_such(game: FakeGame) -> None:
    game.silent.add("state")
    with pytest.raises(ToolError, match="picked up .* no result"):
        harness.send(game.root, {"command": "state"}, 1)
    assert len(list((game.root / "processing").iterdir())) == 1


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b'{"command":"state","ok":tr', "malformed result"),
        (b"[]", "malformed result"),
        (b'{"command":"state"}', "malformed result"),
        (b'{"command":"other","ok":true,"result":{}}', "malformed result"),
        (b'{"command":"state","ok":false}', "malformed result"),
    ],
)
def test_malformed_results_are_a_tool_error_naming_the_file(game: FakeGame, raw: bytes, message: str) -> None:
    game.raw["state"] = raw
    with pytest.raises(ToolError, match=message) as error:
        harness.send(game.root, {"command": "state"}, 1)
    assert "results/" in str(error.value)


def test_a_partially_written_result_is_retried_until_complete(game: FakeGame) -> None:
    good = {"command": "state", "ok": True, "result": {"assisted": False}}
    writes: list[str] = []
    game.pick_up = False

    def sleep(seconds: float) -> None:
        game.now += seconds
        for path in (game.root / "commands").glob("*.json"):
            os.rename(path, game.root / "processing" / path.name)
        for path in (game.root / "processing").glob("*.json"):
            writes.append(path.name)
            (game.root / "results" / path.name).write_text('{"command":"sta' if len(writes) == 1 else json.dumps(good))
            if len(writes) == 2:
                os.rename(path, game.root / "done" / path.name)

    envelope = harness.send(game.root, {"command": "state"}, 5, harness.Timing(lambda: game.now, sleep))
    assert envelope == good
    assert len(writes) == 2


def test_a_colliding_name_never_overwrites_an_existing_file(game: FakeGame, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "SEQUENCE", iter([7, 7, 8]))
    monkeypatch.setattr(harness.time, "time_ns", lambda: 1000)
    monkeypatch.setattr(os, "getpid", lambda: 42)
    first = harness.unique_name(game.root, "state")
    (game.root / "done" / first).write_text("old evidence")
    second = harness.unique_name(game.root, "state")
    assert first != second
    assert (game.root / "done" / first).read_text() == "old evidence"


def test_two_commands_in_the_same_nanosecond_get_distinct_names(game: FakeGame, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness.time, "time_ns", lambda: 1000)
    monkeypatch.setattr(harness, "SEQUENCE", itertools.count())
    assert harness.unique_name(game.root, "state") != harness.unique_name(game.root, "state")


@pytest.mark.parametrize("variant", ["bogus", "Offline", ""])
async def test_an_unknown_variant_is_a_tool_error(game: FakeGame, variant: str) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": variant})
    assert result.is_error
    assert "variant must be one of offline, forest" in text(result)


async def test_a_title_that_is_not_installed_is_a_tool_error(game: FakeGame) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": "forest"})
    assert result.is_error
    assert "MBVK00008 is not installed" in text(result)
    assert queued(game.root) == []


async def test_a_build_without_a_harness_folder_says_so(game: FakeGame) -> None:
    shutil.rmtree(game.root)
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": "offline"})
    assert result.is_error
    assert "no harness folder" in text(result)
    assert "COMBAT_HARNESS=ON" in text(result)
    assert not game.root.exists()


async def test_the_variant_defaults_to_the_running_title(game: FakeGame, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    write_installed_title(tmp_path / "control/portable", "MBVK00008", "Forest")
    forest = tmp_path / "control/portable/fs/ux0/data/megabonk-forest/harness"
    for folder in FOLDERS:
        (forest / folder).mkdir(parents=True)
    forest_game = FakeGame(forest)
    monkeypatch.setattr(harness, "TIMING", forest_game.timing())
    world = World(settings.vita3k_bin())
    world.add_running("-r", "MBVK00008")
    monkeypatch.setattr(server, "RUNTIME", world.runtime())
    async with Client(server.mcp) as client:
        assert body(await client.call_tool("state", {}))["command"] == "state"
    assert [c["command"] for c in forest_game.seen] == ["state"]


async def test_without_a_variant_and_no_running_title_the_tool_asks_for_one(game: FakeGame, monkeypatch) -> None:
    monkeypatch.setattr(server, "RUNTIME", World(settings.vita3k_bin()).runtime())
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {})
    assert result.is_error
    assert "pass variant" in text(result)


@pytest.mark.parametrize("flaw", ["not_portable", "no_marker", "bin_elsewhere", "symlinked"])
async def test_a_profile_that_is_not_the_dedicated_one_is_refused_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flaw: str
) -> None:
    real = tmp_path / "control"
    make_profile(tmp_path)
    data, binary = real / "portable", real / "Vita3K.app/Contents/MacOS/Vita3K"
    if flaw == "not_portable":
        data = data.rename(real / "Vita3K")
    elif flaw == "no_marker":
        (data / harness.MARKER).unlink()
    elif flaw == "bin_elsewhere":
        binary = tmp_path / "Applications/Vita3K.app/Contents/MacOS/Vita3K"
    else:
        link = tmp_path / "other/portable"
        link.parent.mkdir()
        link.symlink_to(data)
        data = link
    monkeypatch.setenv("VITA3K_DATA", str(data))
    monkeypatch.setenv("VITA3K_BIN", str(binary))
    before = snapshot(tmp_path)
    async with Client(server.mcp) as client:
        results = [await client.call_tool("state", {"variant": "offline"})]
        results += [await client.call_tool(name, args | {"variant": "offline"}) for name, args in MUTATING.items()]
    assert all(r.is_error for r in results)
    assert "dedicated" in text(results[0])
    assert snapshot(tmp_path) == before


async def test_the_real_application_support_profile_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    support = tmp_path / "Library/Application Support/Vita3K/Vita3K"
    (support / "fs/ux0/data").mkdir(parents=True)
    (support / harness.MARKER).write_text("")
    monkeypatch.setenv("VITA3K_DATA", str(support))
    monkeypatch.setenv("VITA3K_BIN", str(tmp_path / "Applications/Vita3K.app/Contents/MacOS/Vita3K"))
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": "offline"})
    assert result.is_error
    assert "named portable" in text(result)


async def test_no_tool_touches_the_save_slot_or_prints(game: FakeGame, capsys) -> None:
    progress = game.root.parent / "progress"
    before = (progress.read_bytes(), progress.stat().st_mtime_ns)
    async with Client(server.mcp) as client:
        await client.call_tool("state", {})
        for name, args in MUTATING.items():
            assert not (await client.call_tool(name, args | {"variant": "offline"})).is_error, name
    assert (progress.read_bytes(), progress.stat().st_mtime_ns) == before
    assert queued(game.root) == []
    assert capsys.readouterr().out == ""


async def test_every_mutating_tool_marks_itself_assisted_whatever_the_game_says(game: FakeGame) -> None:
    game.answers["interact"] = {"command": "interact", "ok": True, "result": {"interacted": False}}
    game.answers["teleport"] = {"command": "teleport", "ok": True, "result": {"assisted": False, "position": [3.5, -2]}}
    async with Client(server.mcp) as client:
        for name, args in MUTATING.items():
            out = body(await client.call_tool(name, args | {"variant": "offline"}))
            assert out["assisted"] is True, name
            assert out["ok"] is True
    assert [c["command"] for c in game.seen] == [
        "teleport",
        "invulnerable",
        "spawns",
        "kill-enemies",
        "interact",
        "dismiss-levelup",
        "load-level",
    ]


async def test_state_reports_the_games_own_assisted_flag_and_the_result_untouched(game: FakeGame) -> None:
    result = {"screen": "run", "tick": 12, "player": {"position": [1, 2]}, "assisted": True}
    game.answers["state"] = {"command": "state", "ok": True, "result": result}
    async with Client(server.mcp) as client:
        out = body(await client.call_tool("state", {"variant": "offline"}))
        assert out == {"command": "state", "ok": True, "result": result, "assisted": True}
        game.answers["state"] = {"command": "state", "ok": True, "result": {"screen": "run", "assisted": False}}
        assert body(await client.call_tool("state", {"variant": "offline"}))["assisted"] is False
        game.answers["state"] = {"command": "state", "ok": True, "result": {"screen": "run"}}
        assert body(await client.call_tool("state", {"variant": "offline"}))["assisted"] is None


async def test_game_errors_and_pc_only_arguments_become_tool_errors(game: FakeGame) -> None:
    game.answers["interact"] = {"command": "interact", "ok": False, "error": "no interactable matches 'portal'"}
    async with Client(server.mcp) as client:
        refused = await client.call_tool("interact", {"type": "portal", "variant": "offline"})
        forced = await client.call_tool("interact", {"type": "portal", "force": True, "variant": "offline"})
        pc_load = await client.call_tool("load", {"level": "levels/thps.mblevel.json", "variant": "offline"})
    assert refused.is_error and "no interactable matches 'portal'" in text(refused)
    assert forced.is_error and "force" in text(forced)
    assert pc_load.is_error and "level" in text(pc_load)
    assert [c["command"] for c in game.seen] == ["interact"]


async def test_the_server_lists_the_harness_tools_and_not_the_pc_only_ones() -> None:
    async with Client(server.mcp) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert {"state", "teleport", "invulnerable", "spawns", "kill_enemies", "interact", "dismiss_levelup", "load"} <= names
    assert not names & PC_ONLY


def test_the_offline_app_folder_name_matches_the_game() -> None:
    assert harness.APPS["offline"] == ("MBVK00009", OFFLINE_APP)
    assert harness.APPS["forest"] == ("MBVK00008", "megabonk-forest")


async def test_an_app_folder_symlinked_out_of_the_profile_is_refused(game: FakeGame, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere/harness"
    for folder in FOLDERS:
        (elsewhere / folder).mkdir(parents=True)
    shutil.rmtree(game.root)
    game.root.symlink_to(elsewhere)
    before = snapshot(tmp_path / "elsewhere")
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": "offline"})
    assert result.is_error
    assert "outside the profile" in text(result)
    assert snapshot(tmp_path / "elsewhere") == before


@pytest.mark.parametrize("timeout", [0, -1, 121])
async def test_a_timeout_outside_the_allowed_range_is_refused(game: FakeGame, timeout: float) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("state", {"variant": "offline", "timeout": timeout})
    assert result.is_error
    assert "timeout" in text(result)
    assert queued(game.root) == []
