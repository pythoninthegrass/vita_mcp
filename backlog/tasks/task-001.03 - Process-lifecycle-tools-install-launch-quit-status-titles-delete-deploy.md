---
id: TASK-001.03
title: 'Process lifecycle tools: install, launch, quit, status, titles, delete, deploy'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.02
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
- [ ] #1 Tests first, against the fake Vita3K, for launch, quit escalation, status, titles and delete
- [ ] #2 A second launch quits the first instead of leaving two processes
- [ ] #3 Bad title IDs and a missing binary raise ToolError before any process starts
- [ ] #4 No test sends a real signal (conftest guard)
<!-- AC:END -->
