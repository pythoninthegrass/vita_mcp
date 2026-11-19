# vita_mcp

An MCP server that drives the [Vita3K](https://github.com/Vita3K/Vita3K) emulator, so [vita_ssh](https://github.com/pythoninthegrass/vita_ssh) changes can be installed, run, observed and exercised on a Mac without the physical Vita, and so the emulator can mirror a jailbroken PS Vita as closely as an emulator allows.

## Status

Scaffold only: packaging and lint configuration, no server code. The work is tracked in `backlog/` (`backlog task list --plain`), starting from TASK-001.

## Development

- `task test`: run the tests (`uv run pytest`).
- `task lint`: ruff check and format check, plus markdownlint, all read-only.
- `task format`: apply ruff formatting.

## License

Unlicense. See `LICENSE.md`.
