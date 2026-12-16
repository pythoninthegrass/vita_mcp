"""A stand-in for the offline preview as a route sees it: menus, one planar map, a shrine, a boss, level-ups and death, on a fake clock."""

from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import route

SPEED = 6.0
SHRINE_RANGE = 5.0
OFFERS = 3
TITLE, CHARACTER, RUN = 0, 3, 2
PLAY, UPGRADE, DEFEAT, EXITED = 0, 1, 2, 3
STICKS = {
    "leftstick_left": (-1, 0),
    "leftstick_right": (1, 0),
    "leftstick_up": (0, -1),
    "leftstick_down": (0, 1),
}


class FakeRouteGame:
    def __init__(self, evidence: Path, **options: object) -> None:
        self.evidence = evidence
        self.now = 0.0
        self.screen = TITLE
        self.cursor_character = 0
        self.cursor_tier = 0
        self.unlocked_tiers = {0, 1, 2}
        self.cl4nk_owned = True
        self.fight_seconds = 5.0
        self.level_ups: list[float] = []
        self.die_at: float | None = None
        self.wall_x: float | None = None
        self.wall_gap_z: float | None = None
        self.start_broken = False
        self.stuck_cursor = False
        self.refuse_teleport_on_shrine = False
        self.max_offer_index = OFFERS - 1
        self.unsupported_load = False
        self.state_error: ToolError | None = None
        self.leak_assisted = False
        self.refuse_interact = False
        self.invulnerable = False
        self.persist_cursor = False
        for key, value in options.items():
            if not hasattr(self, key):
                raise AttributeError(key)
            setattr(self, key, value)
        self.presses: list[tuple[list[str], int]] = []
        self.commands: list[dict] = []
        self.state_calls = 0
        self.shots: list[str] = []
        self.chosen: list[int] = []
        self.reset_run()
        self.quit = False

    def reset_run(self) -> None:
        self.phase = PLAY
        self.character: str | None = None
        self.tier = 0
        self.stage = 0
        self.x = 0.0
        self.z = 0.0
        self.ticks = 0
        self.run_time = 0.0
        self.boss_spawned = False
        self.boss_defeated = False
        self.portal_open = False
        self.final_arena = False
        self.boss_since = 0.0
        self.assisted = False
        self.invulnerable = False
        self.cursor_offer = 0
        self.pending = sorted(self.level_ups)

    @property
    def shrine(self) -> tuple[float, float]:
        return (20.0 + 8 * self.stage, 0.0)

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)

    def distance(self) -> float:
        return ((self.x - self.shrine[0]) ** 2 + (self.z - self.shrine[1]) ** 2) ** 0.5

    def advance(self, seconds: float, move: tuple[float, float] = (0, 0)) -> None:
        self.now += seconds
        if self.screen != RUN or self.phase != PLAY:
            return
        self.step_move(move, seconds)
        self.ticks += int(seconds * 60)
        self.run_time += seconds
        if self.boss_spawned and not self.boss_defeated:
            self.boss_since += seconds
            if self.boss_since >= self.fight_seconds:
                self.boss_defeated = True
                self.portal_open = self.final_arena or self.stage < self.tier
        if self.die_at is not None and self.run_time >= self.die_at and not self.invulnerable:
            self.phase = DEFEAT
        elif self.pending and self.run_time >= self.pending[0]:
            self.pending.pop(0)
            self.phase = UPGRADE
            if not self.persist_cursor:
                self.cursor_offer = 0

    def step_move(self, move: tuple[float, float], seconds: float) -> None:
        dx, dz = move
        if not (dx or dz):
            return
        scale = SPEED * seconds / max(1.0, (dx * dx + dz * dz) ** 0.5)
        new_x, new_z = self.x + dx * scale, self.z + dz * scale
        if self.wall_x is not None and self.x < self.wall_x <= new_x and (self.wall_gap_z is None or self.z > self.wall_gap_z):
            new_x = self.wall_x - 0.01
        self.x, self.z = new_x, new_z

    def press(self, buttons: list[str], hold_ms: int) -> None:
        self.presses.append((list(buttons), hold_ms))
        move = (0.0, 0.0)
        for name in buttons:
            vector = STICKS.get(name)
            if vector:
                move = (move[0] + vector[0], move[1] + vector[1])
        edges = [name for name in buttons if name not in STICKS and not name.startswith("rightstick")]
        self.advance(hold_ms / 1000 + 0.04, move)
        for name in edges:
            self.edge(name)

    def edge(self, name: str) -> None:
        if name == "start":
            if self.screen == TITLE:
                raise AssertionError("Start on the title screen quits the app")
            if not self.start_broken:
                self.screen = TITLE
                self.reset_run()
        elif self.screen == TITLE and name == "cross":
            self.screen = CHARACTER
        elif self.screen == CHARACTER:
            self.character_edge(name)
        elif self.screen == RUN and self.phase == UPGRADE:
            self.upgrade_edge(name)
        elif self.screen == RUN and name == "square" and self.phase == PLAY:
            self.interact()

    def character_edge(self, name: str) -> None:
        if name == "left" and not self.stuck_cursor:
            self.cursor_character = max(0, self.cursor_character - 1)
        elif name == "right" and not self.stuck_cursor:
            self.cursor_character = min(len(route.CHARACTERS) - 1, self.cursor_character + 1)
        elif name == "up":
            self.cursor_tier = max(0, self.cursor_tier - 1)
        elif name == "down":
            self.cursor_tier = min(2, self.cursor_tier + 1)
        elif name == "cross":
            owned = route.CHARACTERS[self.cursor_character] != "CL4NK" or self.cl4nk_owned
            if self.cursor_tier in self.unlocked_tiers and owned:
                self.start_run(route.CHARACTERS[self.cursor_character], self.cursor_tier, 0)

    def upgrade_edge(self, name: str) -> None:
        if name == "up":
            self.cursor_offer = max(0, self.cursor_offer - 1)
        elif name == "down":
            self.cursor_offer = min(OFFERS - 1, self.cursor_offer + 1)
        elif name == "cross":
            self.chosen.append(self.cursor_offer)
            self.phase = PLAY

    def start_run(self, character: str, tier: int, stage: int) -> None:
        self.reset_run()
        self.screen = RUN
        self.character, self.tier, self.stage = character, tier, stage

    def interact(self) -> bool:
        if self.distance() > SHRINE_RANGE or self.refuse_interact:
            return False
        last_stage = self.tier == 2 and self.stage == 2
        if self.final_arena:
            if self.boss_defeated and self.portal_open:
                self.phase = EXITED
                return True
            return False
        if last_stage:
            self.final_arena = True
            self.boss_spawned = True
            self.boss_since = 0.0
            return True
        if not self.boss_spawned:
            self.boss_spawned = True
            self.boss_since = 0.0
            return True
        if self.boss_defeated and self.portal_open:
            self.stage += 1
            self.x = self.z = 0.0
            self.boss_spawned = self.boss_defeated = self.portal_open = False
            return True
        return False

    def state(self) -> dict:
        self.state_calls += 1
        if self.state_error:
            raise self.state_error
        self.advance(0.3)
        return {
            "screen": self.screen,
            "phase": self.phase,
            "tick": self.ticks,
            "player": {"position": [round(self.x, 2), round(self.z, 2)]},
            "tier": self.tier,
            "stage": self.stage,
            "shield": 10,
            "character": self.character,
            "health": 100,
            "enemies": 3,
            "bossSpawned": self.boss_spawned,
            "bossDefeated": self.boss_defeated,
            "portalOpen": self.portal_open,
            "finalSwarm": False,
            "finalArena": self.final_arena,
            "shrine": list(self.shrine),
            "invulnerable": False,
            "spawns": True,
            "assisted": self.assisted or self.leak_assisted,
        }

    def screenshot(self, label: str) -> str:
        path = self.evidence / f"{label}.png"
        path.write_bytes(b"\x89PNG fake")
        self.shots.append(label)
        return str(path)

    def command(self, payload: dict) -> dict:
        self.commands.append(payload)
        self.assisted = True
        self.advance(0.3)
        verb = payload["command"]
        if verb == "load-level":
            return self.load(payload)
        if verb == "invulnerable":
            self.invulnerable = True
            return {"invulnerable": True}
        if verb == "teleport":
            return self.teleport(payload)
        if verb == "interact":
            return {"interacted": self.interact()}
        if verb == "kill-enemies":
            found = self.boss_spawned and not self.boss_defeated
            if found:
                self.boss_defeated = True
                self.portal_open = self.final_arena or self.stage < self.tier
            return {"found": int(found), "killed": int(found)}
        if verb == "dismiss-levelup":
            return self.dismiss(payload)
        raise ToolError(f"{verb}: unknown command")

    def load(self, payload: dict) -> dict:
        if self.unsupported_load:
            raise ToolError("load-level: unsupported tier")
        self.start_run(payload["character"], payload["tier"], payload.get("stageIndex", 0))
        self.assisted = True
        return {"character": self.character, "tier": self.tier, "stage": self.stage}

    def teleport(self, payload: dict) -> dict:
        position = payload["position"]
        if self.refuse_teleport_on_shrine and list(position) == list(self.shrine):
            raise ToolError("teleport: the spot is outside the map")
        self.x, self.z = position
        return {"position": position}

    def dismiss(self, payload: dict) -> dict:
        if self.phase != UPGRADE:
            return {"dialogWasOpen": False, "chosen": None}
        choice = payload["choice"]
        if choice > self.max_offer_index:
            raise ToolError("dismiss-levelup: choice is beyond the offered upgrades")
        self.chosen.append(choice)
        self.phase = PLAY
        return {"dialogWasOpen": True, "chosen": f"offer-{choice}"}

    def driver(self, assisted: bool = False, cancel_after: int | None = None, progress=None) -> route.Driver:
        calls = {"n": 0}

        def cancelled() -> bool:
            calls["n"] += 1
            return cancel_after is not None and calls["n"] > cancel_after

        return route.Driver(
            press=self.press,
            state=self.state,
            screenshot=self.screenshot,
            command=self.command if assisted else None,
            clock=self.clock,
            sleep=self.sleep,
            progress=progress or (lambda message: None),
            cancelled=cancelled,
        )
