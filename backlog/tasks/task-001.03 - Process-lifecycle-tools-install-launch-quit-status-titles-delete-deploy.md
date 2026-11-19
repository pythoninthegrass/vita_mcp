---
id: TASK-001.03
title: 'Process lifecycle tools: install, launch, quit, status, titles, delete, deploy'
status: Done
assignee:
  - claude
created_date: '2026-11-19T17:30:00Z'
updated_date: '2026-11-19T21:49:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.02
modified_files:
  - src/vita_mcp/vita3k.py
  - src/vita_mcp/server.py
  - tests/conftest.py
  - tests/helpers.py
  - tests/fake_vita3k.py
  - tests/test_vita3k.py
  - tests/test_lifecycle_tools.py
parent_task_id: TASK-001
priority: high
ordinal: 4000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Tools over the Vita3K CLI, in src/vita_mcp/vita3k.py plus thin tool wrappers.

Tools: install(vpk, run=False) (positional content-path; if TASK-001.01 shows it always launches, quit right after the install lands unless run is set), launch(title_id, frontend='sdl', log_level?, wait_for?, timeout=30) (quits any running instance, launches with start_new_session=True and stdout/stderr to a state-dir file, records log offsets, optionally waits for a regex; reports progress with ctx.report_progress), quit(timeout=10) (SIGTERM, wait, SIGKILL), status() (pid, uptime, title), titles() (scan fs/ux0/app/*/sce_sys/param.sfo for TITLE and TITLE_ID), delete(title_id) ('Vita3K -d'), deploy(vpk, title_id, wait_for?) (install, launch and wait as one call, for the build-and-check loop).

Process discovery matches the Vita3K binary in the process table. Validate title IDs (9 chars) before launching anything. Keep the ux0:path to host-path mapping in one helper because the SSH tools reuse it.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Tests first, against the fake Vita3K, for launch, quit escalation, status, titles and delete
- [x] #2 A second launch quits the first instead of leaving two processes
- [x] #3 Bad title IDs and a missing binary raise ToolError before any process starts
- [x] #4 No test sends a real signal (conftest guard)
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Design (src/vita_mcp/vita3k.py holds logic, tools in server.py stay thin):
- Runtime dataclass of injectable seams: clock, sleep, processes() (ps -axo pid=,etime=,command=), kill(pid, sig), spawn(argv, out_path). Real defaults; tests pass fakes so no test signals a real process (conftest guard stays).
- validate_title_id (9 chars, [A-Z0-9]) and a missing-binary check run before anything starts; both raise ToolError('<tool>: ...') chained with from.
- host_path('ux0:data/x') -> <data>/fs/ux0/data/x in one helper (SSH tools reuse it); rejects '..' escapes and unknown devices.
- titles(): parse sce_sys/param.sfo (PSF: header, 16-byte index entries, key and data tables) for TITLE and TITLE_ID under fs/ux0/app/*.
- find_running(): match the binary path as a token in the ps command line, so parallel tests with different tmp binaries cannot see each other.
- launch(title_id, frontend='sdl', log_level, wait_for, timeout): quit any instance, record vita3k.log offset, spawn `-w --frontend X -r ID [-l N]` with start_new_session=True and stdout/stderr to <state>/vita3k.out, write <state>/launch.json, optionally wait for a regex in log text after the offset, report progress via ctx.report_progress.
- quit(timeout): SIGTERM, poll until gone, SIGKILL on timeout.
- status(): pid, uptime (ps etime), title from launch.json or `-r` in argv.
- install(vpk, run=False): the CLI installs and always boots (docs/vita3k.md probe 4), so run with -w, wait for 'installed successfully' in the log, then quit unless run is set. Alternative if this proves flaky: unzip the VPK into fs/ux0/app/<TITLEID> (observed working in the probe).
- delete(title_id): `Vita3K -d ID` run to completion with output to a file, with a timeout.
- deploy(vpk, title_id, wait_for): install(run=False) then launch + wait as one call.
- Log helpers (offset, text-after-offset, wait-for-regex) are kept minimal in vita3k.py; TASK-001.04 builds the log tools on them.
Tests first, in tests/test_vita3k.py and tests/test_lifecycle_tools.py, against tests/fake_vita3k.py (a Python script set as VITA3K_BIN that parses the real flags, writes vita3k.log lines, installs a VPK zip into fs/ux0/app, creates sce_sys/param.sfo and exits when a stop file appears). A tests helper builds minimal PSF bytes and VPK zips. Launch and quit tests use a Runtime whose kill writes the stop file; escalation tests use a pure fake process table.
Risks: ps command-line matching of an interpreter-run fake (match on tokens); the real emulator was probed only with the SDL frontend; install-then-quit race with auto-boot.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Red run: tests failed to import (`No module named 'vita_mcp.vita3k'`) before implementation. First green attempt had 10 failures: launch never created the state dir before writing launch.json (real bug, fixed) and the MCP client prefixes tool errors with 'Error executing tool <name>: ' (test now checks a substring).

Result: 67 tests pass (54 new), task lint exit 0, no fake Vita3K processes left behind after the run, `uv run vita-mcp` idle output is 0 bytes, Client lists tools delete, deploy, install, launch, paths, quit, status, titles.

Tests never signal a process: unit tests use an in-memory World; end-to-end tests spawn the fake for real but the Runtime kill seam drops a stop file the fake polls for. The conftest os.kill guard stayed active throughout.

Added beyond the task text: launch fails fast when Vita3K exits before wait_for matches (instead of waiting out the timeout), frontend is limited to sdl|qt, log_level to 0-6, and deploy errors if the VPK installs a different title ID than asked.

UNVERIFIED against the real emulator (nothing was run against the user's profile): `Vita3K -w -d ID` behavior and exit status, the install-then-quit timing with the real 'installed successfully' line, ps command-line matching of the real binary, and that the real vita3k.log appends rather than truncates on launch (offsets assume append). A truncating log would break wait_for.

host_path() (ux0:... to fs/<device>/...) lives in vita3k.py for TASK-001.05 to reuse; log_offset, log_text_since and the _wait_for_log polling are the base for TASK-001.04.

Real-emulator run (2026-11-19, user-approved, real profile, `-w`): found that vita3k.log is truncated on every start, which broke launch's wait_for (offset recorded from the previous process's log). Reproduced by making tests/fake_vita3k.py truncate its log like the real one (4 tests failed), then replaced offset tracking with reset_log() before spawn and reading from the start; log_offset and log_text_since are gone, log_text and reset_log replace them. TASK-001.04 should build on log_text() and must not assume a persistent log across runs.

quit_running now follows megabonk_mods' quit_game: it signals every matching process, SIGKILLs only the survivors, waits again and raises ToolError('quit: Vita3K still running after SIGKILL (pids [...])') if one outlives that; the result carries `pids` (a list) instead of `pid`. Nothing running still counts as quit.

Verified against the real emulator: install of ssh_client_vita.vpk (ROM000069), launch with wait_for 'Game started', status (pid, uptime, title VitaSSH), titles, quit (SIGTERM), `-w -d` delete (exit 0), and that config.yml was left unchanged. 72 tests pass, lint passes. Details in docs/vita3k.md Probe 5.

Superseded: the 'UNVERIFIED against the real emulator' note above was resolved by the real run recorded in the later notes; only the SDL frontend and the vita_ssh client VPK were exercised.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added src/vita_mcp/vita3k.py (process discovery over an injectable Runtime, title ID validation, host_path mapping, PSF/param.sfo parsing, titles, launch, quit, status, install, delete, deploy, and log_text/reset_log helpers) and the install, launch, quit, status, titles, delete and deploy tools in server.py, each validating the encoding first, running blocking work in a thread and reporting progress through ctx.report_progress. quit signals every matching process, SIGKILLs the survivors and fails if one outlives SIGKILL, as megabonk_mods' quit_game does. A second launch quits the running instance first; bad title IDs, a bad wait_for regex and a missing binary raise ToolError before any process starts. 72 tests cover the unit behavior against an in-memory process table and the deploy/status/titles/quit/delete flow against tests/fake_vita3k.py (which truncates its log like the real emulator) through Client(server.mcp); no test sends a real signal. task test and task lint pass. Verified against the real Vita3K and profile: install, launch with wait_for, status, titles, quit, delete, config.yml untouched. That run found vita3k.log is truncated on every start, fixed by removing the stale log before spawning and reading from the start. Remaining risk: only the SDL frontend and the vita_ssh client VPK were exercised; the Qt frontend and other titles are untested.
<!-- SECTION:FINAL_SUMMARY:END -->
