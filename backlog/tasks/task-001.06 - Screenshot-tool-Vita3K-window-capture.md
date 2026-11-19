---
id: TASK-001.06
title: 'Screenshot tool: Vita3K window capture'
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
ordinal: 7000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Vita3K has no screenshot trigger outside a Qt-only unbound hotkey, so capture the window. src/vita_mcp/window.py finds the Vita3K window with Quartz CGWindowListCopyWindowInfo matched by pid (layer 0, on screen), captures it with 'screencapture -x -o -l <window id>' (works unfocused) and returns an inline Image plus the saved path. Options: directory, filename, overwrite=False, scale (shrink only the inline image, as megabonk's _shrink_png does) and crop. Capture into a TemporaryDirectory beside the target, wait for the PNG signature, then publish with hardlink_to so an existing file is never overwritten (os.replace only when overwrite=True).

Needs Screen Recording permission for the terminal or host app; detect the denial and say so in the ToolError instead of returning a blank image. Keep the Quartz calls behind a small seam so tests never capture the screen.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tests first for filename validation, scale and crop bounds, overwrite behavior and the permission-denied message, with the Quartz and screencapture calls faked
- [ ] #2 A real capture of a running Vita3K window returns a valid PNG (manual check, recorded in the task notes)
<!-- AC:END -->
