---
id: TASK-001.12
title: GDB-stub tool group for crash debugging
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.03
parent_task_id: TASK-001
priority: low
ordinal: 13000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Optional. Vita3K's GDB stub listens on port 2159 on all interfaces (one client at a time), enabled only by gdbstub: true in config.yml, and suspends every guest thread until a debugger sends continue. Packets: ?, H, T, p/P, g/G, m/M, z/Z, vCont, vKill, k, qfThreadInfo/qsThreadInfo, qSupported, qXfer:features:read:target.xml. No X, no qRcmd, no input or screenshot support. Tools would attach, read memory and registers, set breakpoints and continue. Because enabling the stub halts every app, it must be an explicit per-launch option, never a default; binding all interfaces also means it should be restricted to localhost or firewalled.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Decision recorded: build it or drop it, with the reason
<!-- AC:END -->
