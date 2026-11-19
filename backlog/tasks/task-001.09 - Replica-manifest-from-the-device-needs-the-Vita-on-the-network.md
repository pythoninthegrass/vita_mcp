---
id: TASK-001.09
title: Replica manifest from the device (needs the Vita on the network)
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - replica
dependencies:
  - TASK-001.05
parent_task_id: TASK-001
priority: medium
ordinal: 10000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. The pasted GameBrew 'List of all Vita homebrew' is the entire catalog, not what is installed, so there is nothing to cross-check until the device is queried. Blocked on the Vita being reachable (it is at the user's home; the Mac was on another network when this was written) and on vitasshd running there. The device address lives in vita_ssh's gitignored CLAUDE.local.md and is not written here.

replica_manifest(): over ssh to the real Vita, record ls /ux0/app with each sce_sys/param.sfo TITLE and TITLE_ID, sizes, ur0:tai/config.txt, the firmware version, whether enso and Adrenaline are present (confirm the Adrenaline title ID on the device; believed PSPEMUCFW, from memory), and ux0:pspemu contents by size only. Output is minified JSON. Optional input: a catalog file (the user's GameBrew paste saved locally) matched by normalized title; report matched, unmatched (not on GameBrew: PSN titles, PSP/PS1 content, unlisted homebrew) and ambiguous names. Read-only on the Vita.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tests first for manifest parsing and catalog matching using fixtures (no device in tests)
- [ ] #2 Run against the real Vita once reachable; the result is recorded in the task notes
- [ ] #3 Unmatched titles are listed, not dropped
<!-- AC:END -->
