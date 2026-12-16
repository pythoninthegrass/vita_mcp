# Game harness tools

`state`, `teleport`, `invulnerable`, `spawns`, `kill_enemies`, `interact`, `dismiss_levelup` and `load` drive the debug command queue that the Megabonk Vita preview carries when it is built with `COMBAT_HARNESS=ON`. The queue is a folder of JSON files in the game's data folder, so no control socket or desktop input is involved. The command contract (names, arguments, result fields) is the "Debug command channel" section of `docs/vita-runtime.md` in the megabonk_mods repository.

## Dedicated profile

Every harness tool, `state` included, writes into the emulator profile, and the game's own `load` and `interact` save progress there. The tools therefore run only against a profile that passes all of these checks, and refuse anything else before touching a file:

- `VITA3K_DATA` is a real directory (not a symlink) named `portable`.
- `VITA3K_BIN` is the patched Vita3K that sits beside it, inside the same parent folder.
- The file `.vita-mcp-harness` exists inside the profile. Create it yourself with `touch "$VITA3K_DATA/.vita-mcp-harness"` once you know the profile holds no save data you want to keep.

The default profile under `~/Library/Application Support` fails the first two checks. A profile made by copying another one keeps the source's absolute `pref-path` in `config.yml`; edit it to point at the copy's `fs` folder, or the emulator installs into the copy but launches from the source and reports `No installed app matches`. The queue folder `fs/ux0/data/<app>/harness` must also resolve inside the profile.

The tools create files only under that harness folder and delete only the files carrying their own command name. They never open the app's `progress` file or any other save slot.

## Choosing the app

`variant` is `offline` (title `MBVK00009`, data folder `megabonk-vita-offline`) or `forest` (`MBVK00008`, `megabonk-forest`). Omitted, it follows the title that `status` reports as running, and fails with a request for `variant` when none of the two is running. A title that is not installed in the profile, and a profile without a harness folder, are tool errors; the latter names the likely cause, a build made without `COMBAT_HARNESS=ON` (the game creates the folder on its first poll).

## Tools

| Tool | Arguments | Differences from the PC megabonk MCP |
| --- | --- | --- |
| `state` | | Result fields are the preview's own. `player.position` is `[x, z]`. |
| `teleport` | `position` `[x, z]` or `cell` `[cx, cz]` | A 3-number position is refused: the preview has no height. |
| `invulnerable` | `on` | Same. |
| `spawns` | `on` | Same. |
| `kill_enemies` | `target`: `nearest`, `all`, `bosses` | Same. |
| `interact` | optional `type`, optional `max_distance` | `type` is optional. `force` is accepted only to be refused. |
| `dismiss_levelup` | `choice` (default 0) | Same. |
| `load` | optional `character`, `tier`, `stage`, `seed` | Takes a character, tier and stage instead of a level file. `level`, `map` and `unseeded` are accepted only to be refused before anything is sent. Characters are `Sir Oofie`, `Fox` and `CL4NK`. |

Every tool also takes `variant` and `timeout` (seconds, default 10, at most 120). The PC commands `dismiss_offers`, `kill` and the editor commands are not exposed because the game answers `unknown command` to them. Arguments are checked before any file is written, and a command over 512 bytes is refused.

## Output and the assisted marker

A successful call returns `{"command", "ok": true, "result", "assisted"}`. `result` is the game's result object unchanged.

`assisted` tells evidence apart from played input. For every tool except `state` it is `true` whatever the game reports, including when `interact` returns `interacted: false`, because a command went in. For `state` it is the game's own `result.assisted`: `true` once earlier commands changed the run, `false` for a run that only had controller input, and `null` if the game omitted it. A run showing `assisted: true` is a framing or regression aid, not evidence of a played route; only `state` is usable inside a played route. The [route tool](route.md) enforces this: its played mode has no command channel.

A game error (`ok: false`) is a tool error carrying the game's error text.

## Queue protocol

Each call writes `commands/<name>.tmp` with an exclusive create and renames it to `.json`. The name is `<time_ns>-<pid>-<sequence>-<verb>.json` and is checked against all five queue folders, so it never overwrites an earlier file. The tool polls `results/<name>` every 50 ms. A result that is not yet valid JSON is retried until the deadline, then reported as malformed with its path; a result with the wrong shape is reported as malformed at once.

When the deadline passes with the command still in `commands/`, the tool withdraws it so it cannot run later and says the game never picked it up. When the command is in `processing/` it says the game picked it up but wrote no result and leaves the file alone. After a result is read, the tool deletes its own `results`, `done`, `rejected` and `commands` files for that name, after waiting up to one second for the game to move the command out of `processing/`. Other files in the folders are never touched. The game reads only `commands/` and sees at most 64 entries of it, so leftovers elsewhere do not slow it down, but `commands/` should stay empty.
