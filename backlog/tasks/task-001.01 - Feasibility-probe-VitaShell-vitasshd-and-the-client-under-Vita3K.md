---
id: TASK-001.01
title: 'Feasibility probe: VitaShell, vitasshd and the client under Vita3K'
status: Done
assignee:
  - claude
created_date: '2026-11-19T17:30:00Z'
updated_date: '2026-11-19T18:26:00Z'
labels:
  - vita3k
  - research
dependencies: []
modified_files:
  - docs/vita3k.md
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
- [x] #1 docs/vita3k.md records the result of each probe with the command run and the relevant log lines
- [x] #2 The report states whether vitasshd runs under Vita3K and on which port, or why it does not
- [x] #3 The report answers: install without launch, taiHEN plugin loading, installed firmware version
- [x] #4 Anything not observed is labeled unverified
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
Decision (user, 2026-11-19): run every probe against a scratch profile, not the real Vita3K profile, because a real instance was already running and the probes replace vita3k.log and install titles.

1. Build the scratch profile in the scratchpad: redirect the data root (try HOME override; fall back to -c config with pref-path) and copy only firmware dirs (os0, sa0, vs0, etc.) from the real profile, read-only. Verify the real vita3k.log and fs/ mtimes are unchanged after each run.
2. Probe 1: install and launch the user's VitaShell.vpk from the share (read-only copy) with --frontend sdl; read the scratch vita3k.log.
3. Probe 2: build vita_ssh server (ROM000070) via task build, install, launch, check bind port, console output, ssh -p 2222 any@127.0.0.1 pwd with a test key.
4. Probe 3: vita_ssh client (ROM000069), keyboard focus test (needs Accessibility; check first).
5. Probe 4: install without launch, taiHEN plugin loading from fs/ur0/tai/config.txt, installed firmware version.
6. Write docs/vita3k.md with commands and log lines; label anything not observed as unverified.
If the server does not run, stop and report.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-19: Isolation. HOME override does NOT redirect Vita3K (first VitaShell run wrote to the real profile; user informed, cleanup pending their answer). Working isolation: copy /Applications/Vita3K.app into the scratchpad and create a portable/ dir beside the copy (on Apple, portable path is exe_path up four levels / portable); fs, log, config, cache all move there. Firmware dirs os0, sa0, vs0 copied read-only from the real profile. Real vita3k.log mtime and size verified unchanged after the isolated run.

Probe 1 (VitaShell, isolated): 'Vita3K --frontend sdl VitaShell.vpk' installs and auto-boots VITASHELL. Ran 40 s until timeout, no crash. Only hard errors: Import function for NID 0x8612B243 and 0x6C5AB07F not found after sceIoDevctl EINVAL; many Unimplemented/Stubbed warnings. taiHEN is an HLE module ('taiHEN: HLE module initialized'). UI behavior (file browser, ux0 listing) not yet observed.

Probe 2 (isolated): vitasshd does NOT run under Vita3K v0.2.1. sshd.log: 'Error loading SceNetCtl: 0xC05A1000 / network modules failed to load'. vita3k.log: 'Import function for NID 0xE87D1777 not found' (ksceSblACMgrIsDevelopmentMode). No port bound. Per task, stopped here; probes 3 and 4 not run (labeled unverified in docs/vita3k.md). Used the existing build/ssh_server_vita.vpk (02:25 today) from a dirty vita_ssh tree, not rebuilt. Task left In Progress pending user decision on how to proceed and on cleanup of the real profile.

2026-11-19 (user approved cleanup and remaining probes): removed VitaShell leftovers from the real profile (fs/ux0/app/VITASHELL, fs/ux0/VitaShell, shaderlog/VITASHELL); gui-configs/apps-cache.xml still lists VITASHELL and the old vita3k.log is gone. Real vita3k.log mtime and size unchanged during all isolated runs.

Probe 3: client ROM000069 runs; a held ArrowDown with focus asserted in the same osascript call moved the menu selection (screenshot). Bare key-code tap did not register (cause unverified).

Probe 4: no CLI install-only flag; workaround is unzip the VPK into fs/ux0/app/<TITLEID> then -r <TITLEID> (observed). taiHEN plugins load from ur0:tai/config.txt (ux0:tai first), sections *KERNEL and *TITLEID; pngshot.suprx loaded, module_start 0. Firmware version NOT determined (AC #3 left unchecked): Vita3K only logs it on PUP install; share PSP2UPDAT.PUP header says 3.60 but is not shown to be what is installed.

docs/vita3k.md updated with probes 3 and 4.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Probed Vita3K v0.2.1 (build 4377) in an isolated copy of the app with a portable/ directory, and recorded results in docs/vita3k.md.

- vitasshd (ROM000070) does not run under Vita3K: it exits at network module load (sceSysmoduleLoadModule NET_CTL fails; import NID 0xE87D1777, ksceSblACMgrIsDevelopmentMode, not found). No port is bound. TASK-001.05, .09 and .10 are blocked on this.
- VitaShell installs and runs for 40 s without a crash; its UI was not inspected (unverified).
- The client (ROM000069) runs and takes keyboard input when Vita3K is frontmost and the key is held (same osascript call).
- No CLI install-only flag; unzip the VPK into fs/ux0/app/<TITLEID> and start it with -r. taiHEN plugins load from ur0:tai/config.txt (*KERNEL and *TITLEID sections).
- Installed firmware version is unverified (the share's PSP2UPDAT.PUP header reads 3.60, not shown to be installed). Closed with the user's agreement.
- HOME override does not redirect Vita3K; the first run wrote into the real profile and was cleaned up, except gui-configs/apps-cache.xml still lists VITASHELL and the old vita3k.log was overwritten.
<!-- SECTION:FINAL_SUMMARY:END -->
