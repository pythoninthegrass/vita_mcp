# vita_mcp

An MCP server that drives the [Vita3K](https://github.com/Vita3K/Vita3K) emulator, so [vita_ssh](https://github.com/pythoninthegrass/vita_ssh) changes can be installed, run, observed and exercised on a Mac without the physical Vita, and so the emulator can mirror a jailbroken PS Vita as closely as an emulator allows.

## Quick start

Install [Vita3K](https://vita3k.org/) and [uv](https://docs.astral.sh/uv/). Configure your MCP client to launch this command over stdio:

```sh
uvx --python 3.13 --from git+https://github.com/pythoninthegrass/vita_mcp vita-mcp
```

Call `paths` to check the resolved settings, then `status` and `titles` to inspect the emulator. On macOS the defaults are `/Applications/Vita3K.app/Contents/MacOS/Vita3K` and `~/Library/Application Support/Vita3K/Vita3K`. Set `VITA3K_BIN` and `VITA3K_DATA` to point at a different executable and its matching data directory. `VITA3K_DATA` tells the server where to look; it does not redirect the emulator. See [portable profile setup and emulator limitations](docs/vita3k.md).

Use `deploy` with a local VPK path, its nine-character `title_id` and an optional `wait_for` log pattern to install, launch and check a build. `install`, `launch`, `quit` and `delete` are also available separately. Lifecycle operations can stop existing instances of the configured emulator. Use `log_tail` and `log_wait` to inspect `vita3k`, `stdout` or `sshd` logs.

Screen capture, input injection and SSH control are not implemented.

## Development

- `task test`: run the tests (`uv run pytest`).
- `task lint`: ruff check and format check, plus markdownlint, all read-only.
- `task format`: apply ruff formatting.

## License

Unlicense. See `LICENSE.md`.
