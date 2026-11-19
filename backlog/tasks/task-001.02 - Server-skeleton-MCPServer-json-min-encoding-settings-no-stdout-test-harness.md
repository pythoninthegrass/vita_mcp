---
id: TASK-001.02
title: >-
  Server skeleton: MCPServer, json-min encoding, settings, no-stdout test
  harness
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.01
parent_task_id: TASK-001
priority: high
ordinal: 3000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. The base every other tool sits on. TDD: failing test first for each helper.

Build: src/vita_mcp/server.py with MCPServer('vita') (from mcp.server import MCPServer; Image, Context and ToolError from mcp.server.mcpserver), _encode() copied in spirit from megabonk_mods (VITA_MCP_ENCODING in json|json-min, default json-min; json keeps indented text plus structured_content, json-min sends text only; a None payload returns empty content; the encoding is validated before any side effect), main() running stdio, and the [project.scripts] vita-mcp entry. src/vita_mcp/settings.py reads env first then .env through python-decouple: VITA3K_BIN (default /Applications/Vita3K.app/Contents/MacOS/Vita3K), VITA3K_DATA (default ~/Library/Application Support/Vita3K/Vita3K), VITA_MCP_SSH_PORT (2222), VITA_MCP_STATE (default ~/.local/state/vita_mcp). First tool: paths() returning the binary, data root, fs root, log paths and state dir.

Rules carried from the reference: stdout is the protocol channel so nothing may print to it (child processes get stdout/stderr redirected to a file or DEVNULL, never inherited); errors are ToolError('<tool>: <actionable message>') chained with from; blocking work goes through anyio.to_thread.run_sync; clock, sleep and process probe are parameters so tests control them.

Tests: tests/conftest.py clears VITA* env, points VITA3K_DATA at tmp_path, and makes os.kill raise so a test can never signal a real process. A fake Vita3K is a small Python script set as VITA3K_BIN that writes log lines, creates fs/ux0/app/<TITLEID> and sleeps until signaled. Tools are driven through mcp.client.Client(server.mcp).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Failing tests were written first for _encode (json, json-min, invalid encoding, None payload) and for settings precedence
- [ ] #2 paths() works through Client(server.mcp) and returns minified JSON text by default
- [ ] #3 A test proves nothing is written to stdout
- [ ] #4 uv run vita-mcp starts and prints nothing until it receives a message
- [ ] #5 task test and task lint pass
<!-- AC:END -->
