---
id: TASK-001.11
title: 'Docs and registration: README, development docs, .mcp.json in both repos'
status: To Do
assignee: []
created_date: '2026-11-19T17:30:00Z'
labels:
  - vita3k
  - docs
dependencies:
  - TASK-001.02
  - TASK-001.03
  - TASK-001.04
  - TASK-001.06
  - TASK-001.07
parent_task_id: TASK-001
priority: medium
ordinal: 12000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Read parent TASK-001 first. README.md sections: install, register, settings (VITA3K_BIN, VITA3K_DATA, VITA_MCP_SSH_PORT, VITA_MCP_STATE, VITA_MCP_ENCODING), tool list, result encoding and why json-min is the default, permissions (Screen Recording, Accessibility). Register the server in vita_mcp's own .mcp.json and in vita_ssh's .mcp.json (uv run --directory <checkout> vita-mcp until it is pushed to GitHub, then uvx --from git+https://github.com/pythoninthegrass/vita_mcp vita-mcp). Add a short 'Emulator loop' section to vita_ssh's docs/development.md and one pointer line in its AGENTS.md. The machine-local checkout path stays out of tracked files.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 README documents every tool that exists and every setting
- [ ] #2 vita_ssh has an Emulator loop section and the registration entry
- [ ] #3 markdownlint passes on the changed files, run read-only (no -f)
<!-- AC:END -->
