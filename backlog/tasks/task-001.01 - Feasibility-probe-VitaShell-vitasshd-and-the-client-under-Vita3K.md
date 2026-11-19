---
id: TASK-001.01
title: 'Feasibility probe: VitaShell, vitasshd and the client under Vita3K'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - research
dependencies: []
parent_task_id: TASK-001
priority: high
ordinal: 2000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Research only, no server code. Goal: find out what actually runs under Vita3K v0.2.1 before any tool is built on an assumption, and write the findings to docs/vita3k.md with the log lines as evidence.

Probes, in order:
1. VitaShell first: install the user's VitaShell.vpk (from the user's PS Vita share) with 'Vita3K --frontend sdl <vpk>', then launch it and read ~/Library/Application Support/Vita3K/Vita3K/vita3k.log. VitaShell depends on taiHEN and kernel modules, so record exactly what works (file browser, ux0: listing, settings) and what fails.
2. vita_ssh server (ROM000070, build with task build in the vita_ssh repo): does it install, start, bind (expected port 2222 because the Mac's sshd holds 22), and print its console? Put a test public key in fs/ux0/data/home/.ssh/authorized_keys, relaunch with -r ROM000070 and try 'ssh -p 2222 any@127.0.0.1 pwd'. Libssh crypto, sceNet sockets, vita2d, UNSAFE linking, sceAppMgr and ScePower are the likely failure points.
3. vita_ssh client (ROM000069): do keyboard presses reach it with the window focused?
4. Open questions: can the CLI install a VPK without launching it; does Vita3K load taiHEN plugins from fs/ur0/tai/config.txt and which types; what firmware version is installed in Vita3K.

If the server does not run under Vita3K, stop and report: the SSH and replica-pull tasks (TASK-001.05, .09, .10) depend on it. Lifecycle, log, screenshot and input tasks stay useful for the client and VitaShell.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 docs/vita3k.md records the result of each probe with the command run and the relevant log lines
- [ ] #2 The report states whether vitasshd runs under Vita3K and on which port, or why it does not
- [ ] #3 The report answers: install without launch, taiHEN plugin loading, installed firmware version
- [ ] #4 Anything not observed is labeled unverified
<!-- AC:END -->
