---
id: TASK-001.05
title: SSH tools against the emulated vitasshd
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - mcp
dependencies:
  - TASK-001.01
  - TASK-001.03
parent_task_id: TASK-001
priority: medium
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Blocked until TASK-001.01 shows vitasshd runs under Vita3K. Tools in src/vita_mcp/ssh.py: ssh_setup() (idempotent), ssh_exec(command, timeout=30, max_bytes) returning status, stdout, stderr and a truncated flag, scp_put(local, remote), scp_get(remote, local), vita_path(path) (map ux0:x or /ux0/x to the host file under fs/, so the emulated filesystem can be read without ssh).

Auth: a dedicated ed25519 key in the state dir, appended to fs/ux0/data/home/.ssh/authorized_keys if absent (never overwrite other keys). Use Apple's /usr/bin/ssh and /usr/bin/scp -s (Homebrew's ssh reports 'No route to host' for the Vita where Apple's connects; see vita_ssh scripts/smoke.sh), BatchMode=yes, a private UserKnownHostsFile, ConnectTimeout, and a hard subprocess timeout. Default port 2222 (VITA_MCP_SSH_PORT).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tests first assert the exact ssh/scp command lines and the authorized_keys append (idempotent, other keys kept)
- [ ] #2 Output over max_bytes is truncated and says so
- [ ] #3 End to end: ssh_exec('pwd') against the emulator returns the Vita home directory with status 0, or the task records why it cannot
- [ ] #4 scp_put then scp_get of a 1 MB file round-trips with the same SHA-1
<!-- AC:END -->
