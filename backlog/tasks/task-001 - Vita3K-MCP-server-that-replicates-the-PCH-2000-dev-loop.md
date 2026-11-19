---
id: TASK-001
title: Vita3K MCP server that replicates the PCH-2000 dev loop
status: To Do
assignee: []
created_date: '2026-11-19T17:29:00Z'
labels:
  - vita3k
  - mcp
dependencies: []
priority: high
ordinal: 1000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Goal: an MCP server in this repo that drives the Vita3K emulator so vita_ssh changes can be built, installed, run, observed and exercised on the Mac without the physical Vita, and so the emulator mirrors the user's jailbroken PCH-2000 as closely as the emulator allows.

Reference implementation: megabonk_mods' src/megabonk_harness/mcp_server.py (MCP Python SDK v2 MCPServer, async tools, blocking work in anyio.to_thread, ToolError for failures, validation before side effects, nothing on stdout, json-min result encoding via json.dumps(payload, separators=(',', ':')) with structured_content left out so payloads are not sent twice). The encoding is chosen by VITA_MCP_ENCODING (json or json-min, json-min default).

Verified facts (Vita3K v0.2.1, build 4377, installed at /Applications/Vita3K.app, firmware present, ux0/app empty at the time of writing):
- CLI: positional content-path installs a .vpk/.zip and runs it; -r TITLEID runs an installed app; --frontend sdl gives a plain window that quits with the app; -d TITLEID deletes; --firmware PUP installs firmware; --pkg with --zrif installs a pkg; -l 0-6 sets the log level; -c sets the config location; -w keeps config.yml unmodified.
- Data root: ~/Library/Application Support/Vita3K/Vita3K holds config.yml, vita3k.log and fs/ (pref-path); fs/ contains ux0, ur0, vs0, os0, uma0, xmc0 and others as plain host directories, so ux0:data/vitasshd/sshd.log is a host file.
- Vita3K has no remote-control API. The only socket it opens itself is the GDB stub on port 2159, enabled only by gdbstub: true in config.yml; it suspends every guest thread until a debugger continues. It has no packets for input or screenshots. The built-in screenshot is a Qt-only hotkey, unbound by default, with no CLI or file trigger. http-enable in config.yml is the guest's emulated sceHttp, not a control API.
- Keyboard input reaches the app only while the Vita3K window has focus (SDL frontend checks SDL_GetKeyboardFocus() == window; Qt clears pressed keys on FocusOut). Button bindings are in config.yml (keyboard-button-cross: KeyX, start: Enter, ...).
- The Mac's own sshd holds port 22, so a vitasshd running under Vita3K falls back to port 2222 (SSHD_PORT_FALLBACK in vita_ssh include/sshd.h). vita_ssh title IDs: client ROM000069, server ROM000070, updater ROM000072.

Replica scope: the physical device is a jailbroken PCH-2000 with HENkaku, enso, Adrenaline and VitaShell installed plus taiHEN plugins (kernel: nonpdrm, 0syscall6; main: henkaku, shellbat, pngshot, download_enabler). Vita3K does not emulate the kernel, so HENkaku, enso and Adrenaline cannot run there; they are recorded in the manifest as state, not replicated. Unverified: whether VitaShell runs under Vita3K, which taiHEN plugin types Vita3K loads, the device firmware version, what the 2020-era PSP2UPDAT.PUP on the share is (the share's PSVUPDAT metadata says 3.73), and the Adrenaline bubble title ID (believed PSPEMUCFW, from memory).

This parent tracks the whole effort; the children are ordered by dependency. Only the base repo and copied config files exist when this task is created; no server code.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Every child task is Done or explicitly deferred with a reason
- [ ] #2 The server is registered in vita_ssh's .mcp.json and a deploy-and-check loop runs end to end on the Mac
- [ ] #3 docs/vita3k.md records what does and does not run under Vita3K, with the log lines as evidence
<!-- AC:END -->
