# Route tool

`play_route` plays a scripted route through the Megabonk Vita preview (the offline title, `MBVK00009`) and returns what happened per stage. It builds on the [game harness tools](harness.md): the same dedicated profile, the same command queue, and the control socket for controller input and frames. The route steps are library functions in `src/vita_mcp/route.py` behind an injectable driver (press, state, screenshot, command, clock, sleep, progress, cancelled), so the logic is tested against a fake game with no emulator.

## Arguments

| Argument | Meaning |
| --- | --- |
| `route` | The map. `forest` is the only one the preview has. `desert` and `graveyard` are refused as missing from the preview; nothing is skipped or substituted. |
| `character` | `Sir Oofie`, `Fox` or `CL4NK` (case and punctuation ignored). |
| `tier` | 0 to 2, the harness numbering of `state` and `load`: 0 is displayed Tier 1, 1 is Tier 2, 2 is Tier 3. |
| `first_stage`, `last_stage` | Stage 0 up to the tier, the numbering of `state.stage`. The defaults are 0 and the tier's last stage. A tier has `tier + 1` stages. |
| `mode` | `played` (default) or `assisted`. |
| `upgrades` | Zero-based level-up offer indexes, cycled in order (default `[0]`). The game's state carries the panel but not the offer names, so a route chooses by index. |
| `stage_seconds`, `max_seconds` | Caps per stage (default 240) and for the whole route (default 900, at most 3600). |
| `stuck_window` | Seconds of commanded movement without displacement before the player counts as stuck (default 6). |
| `evidence_dir` | An absolute directory for the screenshots. The default is a new `routes/route-<id>` folder under the server's state directory (`paths` reports it). |
| `variant` | Must be `offline`; omitted, it follows the running title. The forest title has one character and no tiers. |

Every argument is checked before anything is pressed or sent: an unknown route, character, tier or stage, a stage beyond the tier, a played route that starts after stage 0, and a missing profile marker, title or control socket are tool errors.

## Modes

**Played** uses only controller input (the same `press` the control socket gives) plus the read-only `state` tool. It never sends any other queue command: the driver it runs on has no command channel at all. It starts through the menus (Start back to the title if needed, Cross to the character screen, the D-pad to the character and tier, Cross to start), so it must begin at stage 0. When the run ends, the route reads the game's own `state.assisted`: anything other than `false` turns a pass into a failure with cause `assisted`, because a played route is evidence only while the game agrees nothing was assisted.

The character screen does not expose its selection in `state`, so the route resets the selection (the game clamps rather than wraps), moves to the request and checks `state.character` and `state.tier` once the run starts. A tier the profile has not unlocked, or CL4NK before the purchase, leaves the game on the character screen: the route reports cause `locked` and does not work around it (it does not buy, claim or load anything).

**Assisted** starts with `load`, so it can start at any stage, then makes the player invulnerable so the arrival swarm cannot end the route, and may use `teleport`, `interact`, `kill_enemies` and `dismiss_levelup`. `load` does not check unlock progress, so the result carries `unlock_checks_bypassed: true` whatever the request. Every command sent is listed in `assisted_commands` in order, each with its arguments, `ok` and, when the game refused it, `error`. A teleport the game refuses is retried at four offsets around the shrine. An assisted route is a framing and regression aid, not evidence of a played route.

## Step selection

Both modes share one pure function, `select_step(state, stage)`, which maps the game's state to the next step:

- `dead`, `upgrade` (the level-up panel is open) and `unexpected` (not in a run) come first.
- `approach` and `summon`: walk toward `state.shrine` and press Square within 4 units (the game accepts 5).
- `fight`: the boss is spawned and alive.
- `portal` (the boss is down, `portalOpen`) takes Square at the shrine to enter the next stage. Tier 1 (tier 0) opens no portal, so its only stage completes when the boss is defeated.
- `enter_final` and `exit`: on the last stage of Tier 3 the final-boss point is usable on arrival, with no stage boss first; Square there loads the final arena, and Square at the shrine once its boss is down takes the victory exit.
- `stage_complete`: the game's stage moved past the requested one, or the run ended at the victory exit.

A stage that is not the tier's last completes when the portal is entered, so the game is left at the start of the next stage when `last_stage` is below the tier.

In played mode the route walks with the left stick at full deflection toward the shrine. The fight has no enemy positions to read (`state` carries only the enemy count), so the player backs away from the shrine, where the boss spawns, and turns a quarter each time a wall stops it. This is a heuristic: a route can die, and a result with `cause: death` is a normal outcome, not an error. A level-up panel is answered with the D-pad: Up three times to reset the highlight, Down the chosen index, Cross.

## Stuck, timeout and death

- A player that is told to walk but moves less than one unit over `stuck_window` seconds is stuck. The recovery is a detour of 600 ms: a quarter turn one way, then the other way, then straight back. Three detours without getting closer to the shrine fail the route with cause `stuck`. A game whose tick stops advancing over the window fails with cause `stuck` too.
- A stage over `stage_seconds` or a route over `max_seconds` fails with cause `timeout`.
- A defeated player fails with cause `death` and the stage reached.

## Result

```json
{
  "ok": false,
  "mode": "played",
  "route": "forest",
  "character": "Sir Oofie",
  "tier": 0,
  "displayed_tier": 1,
  "first_stage": 0,
  "last_stage": 0,
  "stage_reached": 0,
  "cause": "death",
  "detail": "the player was defeated in stage 0",
  "seconds": 21.4,
  "stages": [{"stage": 0, "outcome": "failed", "seconds": 18.4, "evidence": ["<evidence_dir>/stage0-start.png"], "upgrades": [0, 0]}],
  "evidence": ["<evidence_dir>/character-screen.png"],
  "assisted_commands": [],
  "unlock_checks_bypassed": false,
  "game_assisted": false,
  "recovery": {"recovered": true, "screen": "title", "presses": 1},
  "variant": "offline",
  "evidence_dir": "<evidence_dir>"
}
```

`stage_reached` is `null` when the route failed before any stage began (a locked tier). `cause` is one of `death`, `stuck`, `timeout`, `locked`, `unexpected`, `assisted`, `error` (a tool or transport failure, with its text in `detail`) or `cancelled`. `evidence` holds the pre-run screenshots; each stage lists its own, taken at the start, when the boss spawns, at the portal or exit, on completion and at a failure. The paths are absolute paths on the machine running the server; they appear in results only.

## Recoverable state

After any failure the route returns the game to the **title screen** and reports it in `recovery`: it reads `state`, presses Start while the screen is not the title, and reads again, at most three presses. Start on the title screen quits the app, so it is never pressed there. When the title is not reached, `recovery.recovered` is `false` with a `hint`: relaunch the offline title with the `launch` tool and rerun. A route that succeeds is left where it ended, so the caller can look at the result screen.

## Long runs

The tool is one blocking call that sends a progress notification at each stage and milestone, with the two caps above as a hard limit. A route needs exclusive use of the controller, so a start, status and stop tool set would add state and orphaned workers without allowing any concurrency; a second `play_route` while one runs is refused. Cancelling the call stops the route at its next step, and it then recovers to the title.

## Progress saves

Played routes are normal gameplay: the game writes its own progress in the profile (silver, clears, quest flags). The route never opens the progress file or any other save slot, and the profile checks of the harness tools apply, so use a scratch profile.
