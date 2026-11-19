---
id: TASK-001.02
title: >-
  Server skeleton: MCPServer, json-min encoding, settings, no-stdout test
  harness
status: Done
assignee:
  - claude
created_date: '2026-11-19T17:30:00Z'
updated_date: '2026-11-19T18:49:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.01
modified_files:
  - pyproject.toml
  - src/vita_mcp/settings.py
  - src/vita_mcp/server.py
  - tests/conftest.py
  - tests/test_settings.py
  - tests/test_server.py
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
- [x] #1 Failing tests were written first for _encode (json, json-min, invalid encoding, None payload) and for settings precedence
- [x] #2 paths() works through Client(server.mcp) and returns minified JSON text by default
- [x] #3 A test proves nothing is written to stdout
- [x] #4 uv run vita-mcp starts and prints nothing until it receives a message
- [x] #5 task test and task lint pass
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Tests first (red): tests/conftest.py (clear VITA* env, VITA3K_DATA -> tmp_path, no .env, os.kill guard); tests/test_settings.py (env > .env > default, for the four settings); tests/test_server.py (_encode json / json-min / invalid / None, encoding validated before side effects, paths() via Client(server.mcp) returns minified JSON, nothing on stdout).
2. Confirm the tests fail for the right reason (module missing).
3. Green: src/vita_mcp/settings.py (python-decouple, env then .env, lazy lookup so tests can redirect the .env path); src/vita_mcp/server.py (MCPServer('vita'), _encoding/_encode, paths tool, main() running stdio); [project.scripts] vita-mcp in pyproject.toml.
4. Verify `uv run vita-mcp` prints nothing until it gets a message (AC #4), then `task test` and `task lint`.
Risks: mcp v2 import paths per the reference (mcp.server.MCPServer, mcp.server.mcpserver, mcp_types); markdownlint is on PATH for task lint.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Red run: pytest failed at conftest import (`cannot import name 'settings' from 'vita_mcp'`) before settings.py and server.py existed. One test then failed on my own mistake (wrap defaults to true) and was corrected; 13 tests pass.

AC #4: `uv run vita-mcp` with an idle stdin for 3 s wrote 0 bytes to stdout and stderr and exited 0; sending an `initialize` message returned a JSON-RPC result naming server `vita`, with empty stderr.

ruff.toml sets fix-only, so any `ruff check` run rewrites files; a diagnostic run applied SIM108 to server.py (behavior unchanged, tests green).

sshd_log path is fs/ux0/data/vitasshd/sshd.log, taken from TASK-001.04. Note docs/vita3k.md found vitasshd does not run under Vita3K v0.2.1, so that log may never exist.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added the server base: settings.py (env, then .env, then default, via python-decouple; bin, data, state, ssh port, encoding), server.py (MCPServer('vita'), _encoding/_encode for json and json-min with validation before any work, paths() tool, main() on stdio) and the vita-mcp script entry. Tests (13) cover _encode in both encodings, an invalid encoding, a None payload, settings precedence, paths() through Client(server.mcp) returning minified JSON, and empty stdout. conftest.py clears VITA* env, points data and state at tmp_path, hides the real .env and makes os.kill raise. Verified: task test (13 passed), task lint (exit 0), and `uv run vita-mcp` stays silent until it receives a message. Not done: no fake Vita3K script yet (the task text mentions it; it only matters for the lifecycle tools in TASK-001.03), and nothing is committed.
<!-- SECTION:FINAL_SUMMARY:END -->
