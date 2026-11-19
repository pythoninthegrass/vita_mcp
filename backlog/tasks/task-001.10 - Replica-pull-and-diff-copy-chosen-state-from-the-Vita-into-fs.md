---
id: TASK-001.10
title: 'Replica pull and diff: copy chosen state from the Vita into fs/'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - replica
dependencies:
  - TASK-001.09
parent_task_id: TASK-001
priority: medium
ordinal: 11000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. replica_pull(paths) copies chosen app directories, ur0:tai and ux0:data subtrees from the real Vita into the Vita3K fs/ tree with scp -s through vitasshd; replica_diff() reports what differs between the device manifest and fs/. Read-only on the Vita. Large games are opt-in per title; Adrenaline and ux0:pspemu are skipped unless asked. A pulled path is never overwritten without a diff report first. Copied apps need sce_sys/param.sfo and may need Vita3K to rescan; record what the emulator does with an app dir that was copied rather than installed from a VPK.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tests first for path selection, the skip rules and the no-overwrite-without-diff rule
- [ ] #2 A real pull of one small app runs in Vita3K, or the task records why not
- [ ] #3 No write ever goes to the device
<!-- AC:END -->
