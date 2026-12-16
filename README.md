# vita_mcp

An MCP server that drives the [Vita3K](https://github.com/Vita3K/Vita3K) emulator, so [vita_ssh](https://github.com/pythoninthegrass/vita_ssh) changes can be installed, run, observed and exercised on a Mac without the physical Vita, and so the emulator can mirror a jailbroken PS Vita as closely as an emulator allows.

## Quick start

Install [Vita3K](https://vita3k.org/) and [uv](https://docs.astral.sh/uv/). Configure your MCP client to launch this command over stdio:

```sh
uvx --python 3.13 --from git+https://github.com/pythoninthegrass/vita_mcp vita-mcp
```

Call `paths` to check the resolved settings, then `status` and `titles` to inspect the emulator. On macOS the defaults are `/Applications/Vita3K.app/Contents/MacOS/Vita3K` and `~/Library/Application Support/Vita3K/Vita3K`. Set `VITA3K_BIN` and `VITA3K_DATA` to point at a different executable and its matching data directory. `VITA3K_DATA` tells the server where to look; it does not redirect the emulator. See [portable profile setup and emulator limitations](docs/vita3k.md).

Use `deploy` with a local VPK path, its nine-character `title_id` and an optional `wait_for` log pattern to install, launch and check a build. `install`, `launch`, `quit` and `delete` are also available separately. Lifecycle operations can stop existing instances of the configured emulator. Use `log_tail` and `log_wait` to inspect `vita3k`, `stdout` or `sshd` logs.

## Focus-free controls on macOS

The local development build adds `press`, `screenshot`, `pixel` and `request_quit`. They require a Vita3K build with the control socket patch, running with the SDL frontend. Run `uv run vita-mcp` from this checkout to use this version. Stock Vita3K still supports the lifecycle and log tools.

Before starting the server, create a short, private directory with mode `0700` and set `VITA_MCP_CONTROL_DIR` to its absolute path in the server environment. Set `VITA3K_BIN` to the patched executable and `VITA3K_DATA` to its data directory. Launch from the server so the emulator inherits the control directory. Use one instance of that binary at a time. No desktop keyboard events or window captures are used.

- `press` accepts a list of names and `hold_ms` from 1 to 2000. Use `cross`, `circle`, `square`, `triangle`, `start`, `select`, `l1`, `r1`, `up`, `down`, `left`, `right` or a stick direction such as `leftstick_right` or `rightstick_up`. Stick directions are full deflection. The emulator releases the buttons on its own timer.
- `screenshot` returns an inline PNG from the renderer. `pixel` returns the RGBA hex value at `(x, y)` from the top left. Both require a rendered game surface and can stall rendering.
- `request_quit` queues an SDL quit event. Check `status` to confirm shutdown. `quit` remains the signal-based fallback.

The emulator listens on `<pid>.sock` only when enabled. One connection carries three big-endian unsigned 32-bit integers: operation, mask and duration in milliseconds. Operation 1 captures a frame, 2 holds input, and 3 requests shutdown. The mask uses Vita button bits 0–15 and pairs of direction bits for left X, left Y, right X and right Y starting at bit 16, negative first. A successful response is two big-endian 32-bit dimensions followed by RGBA8 bytes for capture, or two zeros otherwise. Rejected requests close without a response.

## Game harness tools

`state`, `teleport`, `invulnerable`, `spawns`, `kill_enemies`, `interact`, `dismiss_levelup` and `load` drive the debug command queue of the Megabonk Vita preview (a `COMBAT_HARNESS=ON` build). They run only against a dedicated portable profile that carries the `.vita-mcp-harness` marker and mark every harness-driven result `assisted`. See [docs/harness.md](docs/harness.md).

`play_route` plays a scripted Forest route (character, tier, stage range) either on controller input plus read-only `state` (played) or with harness commands (assisted), and returns per-stage outcomes, timings and screenshot paths. See [docs/route.md](docs/route.md).

## Development

- `task test`: run the tests (`uv run pytest`).
- `task lint`: ruff check and format check, plus markdownlint, all read-only.
- `task format`: apply ruff formatting.

## License

Unlicense. See `LICENSE.md`.
