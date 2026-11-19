import json
import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError
from vita_mcp import server


def text_of(result) -> str:
    return result.content[0].text


def test_encode_json_min_is_compact_text_only() -> None:
    result = server._encode({"a": 1, "b": [1, 2]})
    assert text_of(result) == '{"a":1,"b":[1,2]}'
    assert result.structured_content is None


def test_encode_json_is_indented_with_structured_content(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA_MCP_ENCODING", "json")
    result = server._encode({"a": 1}, wrap=False)
    assert text_of(result) == json.dumps({"a": 1}, indent=2)
    assert result.structured_content == {"a": 1}


def test_encode_json_wraps_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA_MCP_ENCODING", "json")
    assert server._encode([1, 2], wrap=True).structured_content == {"result": [1, 2]}


def test_encode_invalid_encoding_raises_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA_MCP_ENCODING", "yaml")
    with pytest.raises(ToolError, match="VITA_MCP_ENCODING must be one of json, json-min, got 'yaml'"):
        server._encode({"a": 1})


@pytest.mark.parametrize("encoding", ["json", "json-min"])
def test_encode_none_returns_empty_content(monkeypatch: pytest.MonkeyPatch, encoding: str) -> None:
    monkeypatch.setenv("VITA_MCP_ENCODING", encoding)
    assert server._encode(None).content == []


async def test_paths_returns_minified_json_and_writes_nothing_to_stdout(tmp_path, capsys) -> None:
    async with Client(server.mcp) as client:
        result = await client.call_tool("paths", {})
    assert not result.is_error
    text = text_of(result)
    data = tmp_path / "data"
    expected = {
        "bin": "/Applications/Vita3K.app/Contents/MacOS/Vita3K",
        "data": str(data),
        "fs": str(data / "fs"),
        "vita3k_log": str(data / "vita3k.log"),
        "sshd_log": str(data / "fs/ux0/data/vitasshd/sshd.log"),
        "state": str(tmp_path / "state"),
    }
    assert text == json.dumps(expected, separators=(",", ":"))
    assert capsys.readouterr().out == ""


async def test_paths_with_bad_encoding_is_a_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VITA_MCP_ENCODING", "yaml")
    async with Client(server.mcp) as client:
        result = await client.call_tool("paths", {})
    assert result.is_error
    assert "VITA_MCP_ENCODING" in text_of(result)
