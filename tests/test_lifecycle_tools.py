import json
import pytest
from helpers import make_vpk, write_installed_title
from mcp.client import Client
from pathlib import Path
from vita_mcp import server


def body(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def runtime(live_runtime, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(server, "RUNTIME", live_runtime)
    return live_runtime


async def test_deploy_status_titles_and_quit_against_the_fake(runtime, tmp_path: Path, capsys) -> None:
    vpk = make_vpk(tmp_path / "app.vpk", "ROM000069", "VitaSSH")
    async with Client(server.mcp) as client:
        deployed = await client.call_tool("deploy", {"vpk": str(vpk), "title_id": "ROM000069", "wait_for": "Game started"})
        assert not deployed.is_error, deployed.content[0].text
        assert body(deployed)["installed"] is True
        titles = await client.call_tool("titles", {})
        assert body(titles) == [{"title_id": "ROM000069", "title": "VitaSSH", "path": "ux0:app/ROM000069"}]
        status = body(await client.call_tool("status", {}))
        assert (status["running"], status["title_id"], status["title"]) == (True, "ROM000069", "VitaSSH")
        quit_ = body(await client.call_tool("quit", {}))
        assert quit_["quit"] is True
        assert body(await client.call_tool("status", {})) == {"running": False}
    assert capsys.readouterr().out == ""


async def test_a_second_launch_replaces_the_first_process(runtime, tmp_path: Path) -> None:
    data = tmp_path / "data"
    write_installed_title(data, "ROM000069", "VitaSSH")
    async with Client(server.mcp) as client:
        first = body(await client.call_tool("launch", {"title_id": "ROM000069", "wait_for": "Game started"}))
        second = body(await client.call_tool("launch", {"title_id": "ROM000069", "wait_for": "Game started"}))
        assert first["pid"] != second["pid"]
        assert body(await client.call_tool("status", {}))["pid"] == second["pid"]


async def test_delete_removes_the_installed_title(runtime, tmp_path: Path) -> None:
    write_installed_title(tmp_path / "data", "ROM000069", "VitaSSH")
    async with Client(server.mcp) as client:
        result = await client.call_tool("delete", {"title_id": "ROM000069"})
        assert not result.is_error, result.content[0].text
        assert body(await client.call_tool("titles", {})) == []


async def test_bad_title_id_is_a_tool_error_through_the_client(runtime) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("launch", {"title_id": "nope"})
    assert result.is_error
    assert "launch: title_id must be" in result.content[0].text


async def test_missing_binary_is_a_tool_error_through_the_client(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("VITA3K_BIN", str(tmp_path / "nope"))
    async with Client(server.mcp) as client:
        result = await client.call_tool("launch", {"title_id": "ROM000069"})
    assert result.is_error
    assert "VITA3K_BIN" in result.content[0].text
