import json
import pytest
from fake_game import make_profile
from fake_route_game import FakeRouteGame
from mcp.client import Client
from pathlib import Path
from vita_mcp import control, server


def text(result) -> str:
    return result.content[0].text


def body(result) -> dict:
    assert not result.is_error, text(result)
    return json.loads(text(result))


@pytest.fixture
def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    make_profile(tmp_path)
    monkeypatch.setenv("VITA3K_DATA", str(tmp_path / "control/portable"))
    monkeypatch.setenv("VITA3K_BIN", str(tmp_path / "control/Vita3K.app/Contents/MacOS/Vita3K"))
    monkeypatch.setattr(server, "_running_title", lambda: "MBVK00009")
    monkeypatch.setattr(control, "endpoint", lambda: tmp_path / "control.sock")
    return tmp_path


@pytest.fixture
def forbid_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise AssertionError("a route tried to reach the game")

    monkeypatch.setattr(server, "_route_driver", fail)


def use_fake(monkeypatch: pytest.MonkeyPatch, game: FakeRouteGame) -> list[tuple]:
    built: list[tuple] = []

    def make_driver(variant, evidence, progress, cancel, mode):
        built.append((variant, evidence, mode))
        game.evidence = evidence
        return game.driver(assisted=mode == "assisted", progress=progress)

    monkeypatch.setattr(server, "_route_driver", make_driver)
    return built


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"route": "desert"}, "desert is missing from the preview"),
        ({"route": "graveyard"}, "graveyard is missing from the preview"),
        ({"character": "Tony"}, "unknown character"),
        ({"tier": 3}, "tier must be 0 to 2"),
        ({"tier": 0, "last_stage": 1}, "last_stage must be 0 to 0"),
    ],
)
async def test_an_unsupported_request_is_an_error_before_anything_is_touched(
    ready: Path, forbid_driver: None, arguments: dict, message: str
) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("play_route", arguments)
    assert result.is_error and message in text(result)
    assert not (ready / "state/routes").exists()


async def test_a_profile_that_is_not_the_dedicated_one_is_refused(tmp_path: Path, forbid_driver: None) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("play_route", {})
    assert result.is_error and "dedicated harness profile" in text(result)


async def test_the_forest_title_is_refused_because_it_has_one_character_and_no_tiers(ready: Path, forbid_driver: None) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("play_route", {"variant": "forest"})
    assert result.is_error and "offline title" in text(result)


async def test_a_relative_evidence_directory_is_refused(ready: Path, forbid_driver: None) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("play_route", {"evidence_dir": "shots"})
    assert result.is_error and "evidence_dir must be an absolute path" in text(result)


async def test_a_missing_control_socket_is_refused_before_pressing(ready: Path, forbid_driver: None, monkeypatch) -> None:
    from mcp.server.mcpserver.exceptions import ToolError

    def missing() -> Path:
        raise ToolError("Set VITA_MCP_CONTROL_DIR to a private absolute directory")

    monkeypatch.setattr(control, "endpoint", missing)
    async with Client(server.mcp) as client:
        result = await client.call_tool("play_route", {})
    assert result.is_error and "VITA_MCP_CONTROL_DIR" in text(result)


async def test_a_played_route_returns_the_result_and_the_default_evidence_directory(ready: Path, monkeypatch) -> None:
    game = FakeRouteGame(ready)
    built = use_fake(monkeypatch, game)
    async with Client(server.mcp) as client:
        result = body(await client.call_tool("play_route", {"tier": 0}))
    assert result["ok"] is True and result["mode"] == "played" and result["variant"] == "offline"
    evidence = Path(result["evidence_dir"])
    assert evidence.parent == ready / "state/routes" and evidence.is_dir()
    assert built == [("offline", evidence, "played")]
    assert all(Path(path).parent == evidence for path in result["stages"][0]["evidence"])
    assert game.commands == []


async def test_an_assisted_route_gets_the_command_channel_and_a_given_directory(ready: Path, monkeypatch) -> None:
    game = FakeRouteGame(ready)
    built = use_fake(monkeypatch, game)
    target = ready / "shots/one"
    async with Client(server.mcp) as client:
        result = body(await client.call_tool("play_route", {"mode": "assisted", "tier": 1, "evidence_dir": str(target)}))
    assert result["ok"] and result["mode"] == "assisted" and result["unlock_checks_bypassed"] is True
    assert result["evidence_dir"] == str(target) and target.is_dir()
    assert built[0][2] == "assisted" and result["assisted_commands"]


async def test_a_second_route_is_refused_while_one_is_running(ready: Path, forbid_driver: None) -> None:
    assert server.ROUTE_LOCK.acquire(blocking=False)
    try:
        async with Client(server.mcp) as client:
            result = await client.call_tool("play_route", {})
    finally:
        server.ROUTE_LOCK.release()
    assert result.is_error and "already running" in text(result)


async def test_the_lock_is_released_after_a_route(ready: Path, monkeypatch) -> None:
    use_fake(monkeypatch, FakeRouteGame(ready))
    async with Client(server.mcp) as client:
        body(await client.call_tool("play_route", {}))
        assert not server.ROUTE_LOCK.locked()
        body(await client.call_tool("play_route", {}))


async def test_a_failed_route_is_a_result_not_a_tool_error(ready: Path, monkeypatch) -> None:
    use_fake(monkeypatch, FakeRouteGame(ready, die_at=3.0, fight_seconds=60.0))
    async with Client(server.mcp) as client:
        result = body(await client.call_tool("play_route", {}))
    assert result["ok"] is False and result["cause"] == "death" and result["recovery"]["recovered"] is True
