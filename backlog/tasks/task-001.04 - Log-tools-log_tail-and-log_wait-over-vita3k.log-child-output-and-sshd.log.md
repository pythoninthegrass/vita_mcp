---
id: TASK-001.04
title: 'Log tools: log_tail and log_wait over vita3k.log, child output and sshd.log'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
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
- [ ] #1 Tests first for tail limits, pattern filtering, offsets after a log truncation or rotation, and wait timeout
- [ ] #2 A bad regex raises ToolError before any file is read
- [ ] #3 since_launch ignores lines written before the last launch()
<!-- AC:END -->
