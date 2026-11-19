---
id: TASK-001.07
title: 'Input tool: press Vita buttons by focusing Vita3K and posting key events'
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
ordinal: 8000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. Vita3K reads keyboard state only while its window has focus, so input means: bring Vita3K frontmost (NSRunningApplication activate), confirm it is frontmost, post key down, wait hold_ms, post key up via Quartz CGEventCreateKeyboardEvent + CGEventPost(kCGHIDEventTap). Refuse (ToolError) rather than type into another app if activation fails. The focus steal is stated in the tool description.

Tools: press(buttons, hold_ms=80) taking Vita names (cross, circle, square, triangle, start, select, up, down, left, right, l1, r1, l2, r2, l3, r3, psbutton and the stick directions); type_text(text) for plain keystrokes. Button names map to macOS virtual key codes through the keyboard-button-* entries in config.yml (defaults: cross KeyX, circle KeyC, square KeyZ, triangle KeyV, start Enter, select ShiftRight, arrows, l1 KeyQ, r1 KeyE). Validate every name against that map before sending anything. Needs Accessibility permission. Keep Quartz behind a seam so tests never post events.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tests first for name-to-keycode mapping from a sample config.yml, unknown button rejection before any event, and the refuse-if-not-frontmost path
- [ ] #2 Manual check: press(['cross']) changes the state of a running app, recorded in the task notes
<!-- AC:END -->
