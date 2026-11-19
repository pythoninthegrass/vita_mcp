---
id: TASK-001.13
title: 'Vita3K patch: local control socket for buttons, screenshot and quit'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
updated_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - research
dependencies: []
parent_task_id: TASK-001
priority: low
ordinal: 14000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Optional and out of scope for the first release. Vita3K has no control API, so input needs a focus steal (TASK-001.07) and screenshots need a window capture (TASK-001.06). A small patch to a self-built Vita3K could add a local control socket (press buttons, take a screenshot, quit) with no focus requirement. That means building and maintaining a Vita3K fork, so decide whether the focus-free loop is worth it after TASK-001.06 and .07 have been used for a while.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Decision recorded: pursue or drop, with the reason
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The user has forked Vita3K (origin is the user's GitHub fork, local checkout is a sibling directory of this repo; currently at upstream master f0a191c, the same commit the control-API research read). Patch work happens there, not in this repo. Relevant upstream code found by that research: vita3k/gdbstub/src/gdb.cpp (GDB_SERVER_PORT 2159), take_screenshot() in vita3k/interface.cpp (reachable today only from the Qt keyboard filter, vita3k/gui-qt/.../ctrl_keyboard_filter.cpp), SDL input in the sdl-frontend session.cpp (gated on SDL_GetKeyboardFocus() == window), SDL3 gamepads in vita3k/ctrl/src/ctrl.cpp.
<!-- SECTION:NOTES:END -->
