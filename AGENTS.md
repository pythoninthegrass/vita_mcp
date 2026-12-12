# AGENTS.md

## Project

- MCP server that drives the Vita3K emulator for vita_ssh development. The server implements process management, VPK deployment and log tools. The work is tracked in `backlog/`, starting from TASK-001 (`backlog task list --plain`).
- Reference implementation: megabonk_mods' `src/megabonk_harness/mcp_server.py` (MCP Python SDK v2 `MCPServer`, async tools, `ToolError` for failures, json-min results).
- `task test`, `task lint` (read-only) and `task format` are the entry points. Never pass `-f` to markdownlint: in markdownlint-cli that flag is `--fix`.
- The server's stdout is the protocol channel, so nothing may print to it.
- Machine-local values (addresses, share paths, checkout paths) stay out of tracked files and task notes; put them in the gitignored `CLAUDE.local.md`.

<!-- BACKLOG.MD MCP GUIDELINES START -->
<!-- backlog.md-instructions-version: 1.55.0 -->

<CRITICAL_INSTRUCTION>

## BACKLOG WORKFLOW INSTRUCTIONS

This project uses Backlog.md MCP for all task and project management activities.

**CRITICAL GUIDANCE**

- If your client supports MCP resources, read `backlog://workflow/overview` to understand when and how to use Backlog for this project.
- If your client only supports tools or the above request fails, call `backlog.get_backlog_instructions()` to load the tool-oriented overview. Use the `instruction` selector when you need `task-creation`, `task-execution`, or `task-finalization`.

- **First time working here?** Read the overview resource IMMEDIATELY to learn the workflow
- **Already familiar?** You should have the overview cached ("## Backlog.md Overview (MCP)")
- **When to read it**: BEFORE creating tasks, or when you're unsure whether to track work

These guides cover:
- Decision framework for when to create tasks
- Search-first workflow to avoid duplicates
- Links to detailed guides for task creation, execution, and finalization
- MCP tools reference

You MUST read the overview resource to understand the complete workflow. The information is NOT summarized here.

</CRITICAL_INSTRUCTION>

<!-- BACKLOG.MD MCP GUIDELINES END -->
