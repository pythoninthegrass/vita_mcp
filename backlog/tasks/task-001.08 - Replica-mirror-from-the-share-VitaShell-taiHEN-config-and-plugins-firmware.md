---
id: TASK-001.08
title: 'Replica mirror from the share: VitaShell, taiHEN config and plugins, firmware'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - replica
dependencies:
  - TASK-001.01
parent_task_id: TASK-001
priority: medium
ordinal: 9000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Local only, no device needed. Mirror what the user's PS Vita network share already holds into the Vita3K fs/ tree, never writing to the share. Contents seen (read-only listing): VitaShell.vpk, Autoplugin.vpk, enso.vpk, modoru.vpk, config.txt (taiHEN: kernel plugins nonpdrm.skprx and 0syscall6.skprx; main plugins henkaku.suprx, shellbat.suprx, pngshot.suprx, download_enabler.suprx; henkaku.suprx also for NPXS10015 and NPXS10016), the plugin binaries next to it, PSP2UPDAT.PUP (2020 era, unidentified) and PSVUPDAT/PSVUPDAT.PUP (metadata says 3.73), and a Qcma backup under Backup/ whose APP folder is empty (PSAVEDATA holds PS1/PSP data Vita3K does not read).

Steps: install VitaShell with the CLI; copy config.txt and the plugin files to fs/ur0/tai/ (or ux0/tai/, whichever Vita3K's taiHEN support reads; see TASK-001.01); pick the firmware PUP that matches the device and install it with --firmware. The device firmware version is unknown here: read it from the device (VitaShell settings) in TASK-001.09 rather than guessing, and identify PSP2UPDAT.PUP from its header before using it. Plugins Vita3K cannot load are listed as unsupported, not removed from the mirror. HENkaku, enso and Adrenaline are recorded as installed on the device and not replicable in an emulator (enso is a boot-time exploit tied to a firmware version; Adrenaline is a PSP emulator with kernel access).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 VitaShell is installed in Vita3K or the task records why it cannot be
- [ ] #2 config.txt and plugin files are mirrored under fs/ur0/tai/ and each plugin is marked loaded, ignored or unsupported with evidence
- [ ] #3 The installed firmware version is recorded, and the choice of PUP is justified
- [ ] #4 Nothing on the share is modified
<!-- AC:END -->
