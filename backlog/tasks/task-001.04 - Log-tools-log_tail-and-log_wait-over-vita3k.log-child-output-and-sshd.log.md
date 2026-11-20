---
id: TASK-001.04
title: 'Log tools: log_tail and log_wait over vita3k.log, child output and sshd.log'
status: Done
assignee:
  - Claude
created_date: '2026-11-19T17:30:00Z'
updated_date: '2026-11-19T21:52:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.03
parent_task_id: TASK-001
priority: medium
ordinal: 5000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Tools src/vita_mcp/logs.py: log_tail(source='vita3k', pattern?, since_launch=True, max_lines=50) and log_wait(source, pattern, timeout=30, since_launch=True). Sources: vita3k (<data>/vita3k.log), stdout (the child output file in the state dir) and sshd (fs/ux0/data/vitasshd/sshd.log).

'Since launch' uses the byte offset recorded by launch() rather than a marker line, so it works for any app. Regexes are compiled and validated up front (ToolError on a bad pattern); log_wait polls with anyio.sleep and raises ToolError with the timeout and log path. Read errors return no lines rather than raising.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Tests first for tail limits, pattern filtering, offsets after a log truncation or rotation, and wait timeout
- [x] #2 A bad regex raises ToolError before any file is read
- [x] #3 since_launch ignores lines written before the last launch()
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Tests first (tests/test_logs.py): tail limits, pattern filter, since_launch with a recorded offset, offset reset after truncation (size < offset) and rotation (inode change), bad regex/source/max_lines rejected before any read, wait match, wait timeout message, read errors give no lines, launch() records the sshd offset, end-to-end through the MCP client.
2. src/vita_mcp/logs.py: source paths (vita3k, stdout, sshd), launch record path and offset lookup, sync tail(), async wait() polling with anyio.sleep and reads in a worker thread.
3. vita3k.launch(): record {offset, inode} for sshd.log in launch.json before spawning. vita3k.log is unlinked and the child output file truncated per launch, so their offset is 0 by construction.
4. server.py: log_tail and log_wait tools; paths() reuses logs.sshd_log_path.
5. Run task test and task lint.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Offsets are recorded for sshd.log only ({offset, inode} in launch.json, taken before the spawn). vita3k.log is unlinked and the child output file truncated on every launch, so since_launch reads them from 0. A recorded offset is ignored (read from 0) when the file's inode changed or it is smaller than the offset, which covers truncation and rotation. With no launch record, since_launch reads the whole file.

log_wait takes an `interval` argument (default 0.2s) so tests poll fast; it is not exposed as a tool parameter.

Verified: task test 92 passed, task lint clean. launch.json path moved from vita3k._launch_record to logs.launch_record.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Added log_tail and log_wait (src/vita_mcp/logs.py, registered in server.py) over vita3k.log, the child output file and vita3k's emulated sshd.log. Regexes, source and max_lines are validated before any file is read; unreadable or missing files give no lines. launch() now records the sshd.log size and inode so since_launch skips earlier lines, and the offset is dropped after truncation or rotation. Tests in tests/test_logs.py cover tail limits, pattern filtering, since_launch, truncation, rotation, bad arguments, wait match and timeout, and the tools through the MCP client against the fake emulator. 92 tests pass and task lint is clean. Not exercised against a real Vita3K run.
<!-- SECTION:FINAL_SUMMARY:END -->
