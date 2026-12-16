"""Scripted routes through the Megabonk Vita preview, played on controller input or assisted by harness commands; see docs/route.md."""

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from mcp.server.mcpserver.exceptions import ToolError
from vita_mcp import harness

CHARACTERS = ("Sir Oofie", "Fox", "CL4NK")
MAPS = {"forest": True, "desert": False, "graveyard": False}
MODES = ("played", "assisted")
MAX_TIER = 2
SCREEN_TITLE, SCREEN_RUN, SCREEN_CHARACTER = 0, 2, 3
PHASE_PLAY, PHASE_UPGRADE, PHASE_DEFEAT, PHASE_EXITED = 0, 1, 2, 3
APPROACH_RANGE = 4.0
WALK_SPEED = 6.0
STUCK_DISTANCE = 1.0
MAX_DETOURS = 3
MAX_ATTEMPTS = 4
RECOVERY_PRESSES = 3
MENU_HOLD_MS = 75
DETOUR_HOLD_MS = 600
FIGHT_HOLD_MS = 350
OFFER_SLOTS = 3
START_WAIT_SECONDS = 3.0
TELEPORT_OFFSETS = ((0.0, 0.0), (-1.5, 0.0), (1.5, 0.0), (0.0, 1.5), (0.0, -1.5))
KITE_MIN_MOVE = 0.5
EVIDENCE_AT = {"fight": "boss-spawned", "portal": "portal-open", "exit": "exit-open", "enter_final": "final-entrance"}
COUNTER_CLOCKWISE = {"right": "up", "up": "left", "left": "down", "down": "right"}
CLOCKWISE = {after: before for before, after in COUNTER_CLOCKWISE.items()}
OPPOSITE = {"right": "left", "left": "right", "up": "down", "down": "up"}
RELAUNCH_HINT = "relaunch the offline title (MBVK00009) with the launch tool and rerun"


@dataclass(frozen=True)
class RouteRequest:
    route: str
    character: str
    tier: int
    first_stage: int
    last_stage: int
    mode: str
    upgrades: tuple[int, ...]
    stage_seconds: float
    max_seconds: float
    stuck_window: float


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def plan(
    route: str,
    character: str,
    tier: int,
    first_stage: int = 0,
    last_stage: int | None = None,
    mode: str = "played",
    upgrades: list[int] | tuple[int, ...] = (0,),
    stage_seconds: float = 240.0,
    max_seconds: float = 900.0,
    stuck_window: float = 6.0,
) -> RouteRequest:
    """Check a route request against what the preview has, before anything is pressed or sent."""
    name = route.strip().lower()
    if name not in MAPS:
        raise ToolError(f"unknown route {route!r}; the preview route is forest")
    if not MAPS[name]:
        raise ToolError(
            f"{name} is missing from the preview: the preview has the Forest map only, so it is not skipped or substituted"
        )
    canonical = next((known for known in CHARACTERS if _key(known) == _key(character)), None)
    if canonical is None:
        raise ToolError(f"unknown character {character!r}; the preview has {', '.join(CHARACTERS)}")
    if not _is_int(tier) or not 0 <= tier <= MAX_TIER:
        raise ToolError("tier must be 0 to 2 (displayed Tier 1 to 3)")
    last = tier if last_stage is None else last_stage
    if not _is_int(last) or not 0 <= last <= tier:
        raise ToolError(f"last_stage must be 0 to {tier} for tier {tier}")
    if not _is_int(first_stage) or not 0 <= first_stage <= tier:
        raise ToolError(f"first_stage must be 0 to {tier} for tier {tier}")
    if first_stage > last:
        raise ToolError("first_stage must not be above last_stage")
    if mode not in MODES:
        raise ToolError(f"mode must be played or assisted, got {mode!r}")
    if mode == "played" and first_stage != 0:
        raise ToolError(
            "played mode starts at stage 0: a later stage is reached by playing the earlier ones; use assisted mode to load it"
        )
    if not 0 < max_seconds <= 3600:
        raise ToolError("max_seconds must be above 0 and at most 3600")
    if not stage_seconds > 0:
        raise ToolError("stage_seconds must be above 0")
    if stage_seconds > max_seconds:
        raise ToolError("stage_seconds must not exceed max_seconds")
    if not 0 < stuck_window <= max_seconds:
        raise ToolError("stuck_window must be above 0 and at most max_seconds")
    choices = tuple(upgrades)
    if not choices or not all(_is_int(choice) and choice >= 0 for choice in choices):
        raise ToolError("upgrades must list one or more non-negative integers (zero-based offer indexes)")
    return RouteRequest(
        name, canonical, tier, first_stage, last, mode, choices, float(stage_seconds), float(max_seconds), float(stuck_window)
    )


@dataclass(frozen=True)
class Step:
    kind: str
    detail: str = ""


def _near(state: dict) -> bool:
    return math.dist(state["player"]["position"], state["shrine"]) <= APPROACH_RANGE


def select_step(state: dict, stage: int) -> Step:
    """The next thing a route should do, from the game's state alone."""
    if state["screen"] != SCREEN_RUN:
        return Step("unexpected", f"the game is on screen {state['screen']}, not in a run")
    phase = state["phase"]
    if phase == PHASE_DEFEAT:
        return Step("dead")
    if phase == PHASE_UPGRADE:
        return Step("upgrade")
    tier = state["tier"]
    if phase == PHASE_EXITED:
        if state["finalArena"]:
            return Step("stage_complete")
        return Step("unexpected", "the run ended outside the final arena")
    if state["stage"] > stage:
        return Step("stage_complete")
    near = _near(state)
    if state["finalArena"]:
        if not state["bossDefeated"]:
            return Step("fight")
        return Step("exit" if near else "approach") if state["portalOpen"] else Step("stage_complete")
    if tier == MAX_TIER and state["stage"] == tier:
        return Step("enter_final" if near else "approach")
    if not state["bossSpawned"]:
        return Step("summon" if near else "approach")
    if not state["bossDefeated"]:
        return Step("fight")
    if state["portalOpen"]:
        return Step("portal" if near else "approach")
    return Step("stage_complete")


def direction(dx: float, dz: float) -> list[str]:
    """Stick directions at full deflection toward an offset; world +x is right and +z is down."""
    if dx == 0 and dz == 0:
        return []
    horizontal = "right" if dx > 0 else "left"
    vertical = "down" if dz > 0 else "up"
    if abs(dx) > 2 * abs(dz):
        return [horizontal]
    if abs(dz) > 2 * abs(dx):
        return [vertical]
    return [horizontal, vertical]


def detour(attempt: int, heading: list[str]) -> list[str]:
    """A sidestep away from a blocked heading: a quarter turn each way, then straight back."""
    turns = (COUNTER_CLOCKWISE, CLOCKWISE, OPPOSITE)
    return [turns[attempt % len(turns)][name] for name in heading]


def kite_heading(
    heading: list[str] | None, position: list[float], previous: list[float] | None, shrine: list[float]
) -> list[str]:
    """The stick directions for backing away from the boss: away from the shrine to start, a quarter turn each time a wall blocks it."""
    if heading is None:
        return direction(position[0] - shrine[0], position[1] - shrine[1]) or ["down"]
    if previous is not None and math.dist(position, previous) < KITE_MIN_MOVE:
        return [COUNTER_CLOCKWISE[name] for name in heading]
    return heading


@dataclass(frozen=True)
class UpgradePolicy:
    choices: tuple[int, ...] = (0,)

    def index(self, taken: int) -> int:
        return self.choices[taken % len(self.choices)]


class StuckDetector:
    def __init__(self, window: float, min_move: float) -> None:
        self.window = window
        self.min_move = min_move
        self.anchor: tuple[float, list[float], int] | None = None

    def reset(self) -> None:
        self.anchor = None

    def observe(self, now: float, position: list[float], tick: int, moving: bool) -> str:
        """ok, stuck (movement asked for but no displacement over the window) or frozen (the game's tick did not advance)."""
        if self.anchor is None or math.dist(position, self.anchor[1]) >= self.min_move:
            self.anchor = (now, list(position), tick)
            return "ok"
        started, _, first_tick = self.anchor
        if now - started < self.window:
            return "ok"
        self.anchor = (now, list(position), tick)
        if tick == first_tick:
            return "frozen"
        return "stuck" if moving else "ok"


@dataclass(frozen=True)
class Driver:
    press: Callable[[list[str], int], None]
    state: Callable[[], dict]
    screenshot: Callable[[str], str]
    command: Callable[[dict], dict] | None
    clock: Callable[[], float]
    sleep: Callable[[float], None]
    progress: Callable[[str], None]
    cancelled: Callable[[], bool]


class _Failure(Exception):
    def __init__(self, cause: str, detail: str) -> None:
        super().__init__(detail)
        self.cause = cause
        self.detail = detail


@dataclass
class _Run:
    request: RouteRequest
    driver: Driver
    started: float = 0.0
    stages: list[dict] = field(default_factory=list)
    setup_evidence: list[str] = field(default_factory=list)
    commands: list[dict] = field(default_factory=list)
    last_state: dict | None = None
    taken: int = 0
    marks: set[str] = field(default_factory=set)
    attempts: int = 0
    attempt_kind: str = ""
    detours: int = 0
    best_distance: float | None = None
    kite: list[str] | None = None
    kite_from: list[float] | None = None
    stage_started: float = 0.0

    def __post_init__(self) -> None:
        self.policy = UpgradePolicy(self.request.upgrades)
        self.detector = StuckDetector(self.request.stuck_window, STUCK_DISTANCE)

    @property
    def played(self) -> bool:
        return self.request.mode == "played"

    def read_state(self) -> dict:
        self.last_state = self.driver.state()
        return self.last_state

    def press(self, buttons: list[str], hold_ms: int) -> None:
        self.driver.press(buttons, hold_ms)

    def shot(self, label: str) -> None:
        path = self.driver.screenshot(label)
        (self.stages[-1]["evidence"] if self.stages else self.setup_evidence).append(path)

    def mark(self, label: str) -> None:
        if label not in self.marks:
            self.marks.add(label)
            self.shot(label)

    def check_limits(self) -> None:
        if self.driver.cancelled():
            raise _Failure("cancelled", "the route was cancelled by the caller")
        now = self.driver.clock()
        if now - self.started > self.request.max_seconds:
            raise _Failure("timeout", f"the route exceeded max_seconds ({self.request.max_seconds:g})")
        if self.stages and now - self.stage_started > self.request.stage_seconds:
            raise _Failure("timeout", f"stage {self.stages[-1]['stage']} exceeded stage_seconds ({self.request.stage_seconds:g})")

    def command(self, payload: dict) -> dict:
        assert self.driver.command is not None
        entry = dict(payload)
        self.commands.append(entry)
        try:
            result = self.driver.command(payload)
        except ToolError as error:
            entry.update(ok=False, error=str(error))
            raise
        entry["ok"] = True
        return result

    def recover(self) -> dict:
        """Back to the title screen by Start presses read from state; Start on the title would quit the app, so it is never sent there."""
        presses = 0
        while True:
            try:
                screen = self.driver.state()["screen"]
            except ToolError as error:
                return {"recovered": False, "presses": presses, "reason": str(error), "hint": RELAUNCH_HINT}
            if screen == SCREEN_TITLE:
                return {"recovered": True, "screen": "title", "presses": presses}
            if presses >= RECOVERY_PRESSES:
                return {"recovered": False, "presses": presses, "reason": f"still on screen {screen}", "hint": RELAUNCH_HINT}
            try:
                self.press(["start"], MENU_HOLD_MS)
            except ToolError as error:
                return {"recovered": False, "presses": presses, "reason": str(error), "hint": RELAUNCH_HINT}
            presses += 1
            self.driver.sleep(0.3)

    def start(self) -> None:
        self.check_limits()
        if self.played:
            self.start_played()
        else:
            self.start_assisted()
        state = self.read_state()
        request = self.request
        if state["screen"] != SCREEN_RUN or state["character"] != request.character or state["tier"] != request.tier:
            raise _Failure(
                "unexpected",
                f"the run started as {state['character']!r} at tier {state['tier']}, not {request.character!r} at tier {request.tier}",
            )
        if state["stage"] != request.first_stage:
            raise _Failure("unexpected", f"the run started at stage {state['stage']}, not stage {request.first_stage}")

    def start_assisted(self) -> None:
        request = self.request
        self.command(harness.build_load(request.character, request.tier, request.first_stage, None, None, None, False))
        self.command(harness.build_invulnerable(True))

    def start_played(self) -> None:
        request = self.request
        if not self.recover()["recovered"]:
            raise _Failure("unexpected", "could not reach the title screen before starting")
        self.press(["cross"], MENU_HOLD_MS)
        if self.read_state()["screen"] != SCREEN_CHARACTER:
            raise _Failure("unexpected", "the title screen did not open the character screen")
        self.shot("character-screen")
        index = CHARACTERS.index(request.character)
        steps = ["left"] * (len(CHARACTERS) - 1) + ["up"] * MAX_TIER + ["right"] * index + ["down"] * request.tier
        for name in steps:
            self.press([name], MENU_HOLD_MS)
        self.press(["cross"], MENU_HOLD_MS)
        deadline = self.driver.clock() + START_WAIT_SECONDS
        while self.read_state()["screen"] == SCREEN_CHARACTER:
            if self.driver.clock() >= deadline:
                self.shot("locked")
                raise _Failure(
                    "locked",
                    f"the game did not start {request.character} at tier {request.tier} (displayed Tier {request.tier + 1}): "
                    "the tier is locked or the character is not owned on this profile, and the route does not unlock content",
                )
            self.driver.sleep(0.25)

    def play_stage(self, stage: int) -> None:
        record = {"stage": stage, "outcome": "failed", "seconds": 0.0, "evidence": [], "upgrades": []}
        self.stages.append(record)
        self.stage_started = self.driver.clock()
        self.attempt_kind, self.attempts, self.detours, self.best_distance = "", 0, 0, None
        self.kite, self.kite_from = None, None
        self.detector.reset()
        self.driver.progress(f"stage {stage} started")
        self.shot(f"stage{stage}-start")
        try:
            while True:
                self.check_limits()
                state = self.read_state()
                step = select_step(state, stage)
                if step.kind == "stage_complete":
                    break
                if step.kind in EVIDENCE_AT:
                    self.event(stage, EVIDENCE_AT[step.kind])
                self.guard_motion(state, step)
                self.perform(step, state, stage)
            self.event(stage, "complete")
            record["outcome"] = "completed"
        finally:
            record["seconds"] = round(self.driver.clock() - self.stage_started, 2)

    def event(self, stage: int, name: str) -> None:
        if f"stage{stage}-{name}" not in self.marks:
            self.driver.progress(f"stage {stage}: {name}")
        self.mark(f"stage{stage}-{name}")

    def guard_motion(self, state: dict, step: Step) -> None:
        if step.kind not in ("approach", "fight", "summon", "enter_final", "portal", "exit"):
            return
        moving = self.played and step.kind == "approach"
        verdict = self.detector.observe(self.driver.clock(), state["player"]["position"], state["tick"], moving)
        if verdict == "frozen":
            raise _Failure("stuck", "the game's tick stopped advancing while the player was in play")
        if verdict == "stuck":
            self.detours += 1
            if self.detours > MAX_DETOURS:
                raise _Failure("stuck", f"the player could not reach the shrine after {MAX_DETOURS} detours")
            heading = direction(
                state["shrine"][0] - state["player"]["position"][0], state["shrine"][1] - state["player"]["position"][1]
            )
            self.press([f"leftstick_{name}" for name in detour(self.detours - 1, heading)], DETOUR_HOLD_MS)

    def perform(self, step: Step, state: dict, stage: int) -> None:
        kind = step.kind
        if kind != self.attempt_kind:
            self.attempt_kind, self.attempts, self.best_distance = kind, 0, None
        if kind == "dead":
            self.shot(f"stage{stage}-defeated")
            raise _Failure("death", f"the player was defeated in stage {stage}")
        if kind == "unexpected":
            raise _Failure("unexpected", step.detail)
        if kind == "upgrade":
            self.upgrade()
        elif kind == "approach":
            self.approach(state)
        elif kind == "fight":
            self.fight()
        else:
            self.interact(kind)

    def approach(self, state: dict) -> None:
        position, shrine = state["player"]["position"], state["shrine"]
        distance = math.dist(position, shrine)
        if self.best_distance is None or distance < self.best_distance - STUCK_DISTANCE:
            self.best_distance, self.detours = distance, 0
        if not self.played:
            self.teleport_to_shrine(shrine)
            return
        keys = direction(shrine[0] - position[0], shrine[1] - position[1])
        hold = int(min(500, max(120, distance / WALK_SPEED * 800)))
        self.press([f"leftstick_{name}" for name in keys], hold)

    def teleport_to_shrine(self, shrine: list[float]) -> None:
        refusal = None
        for dx, dz in TELEPORT_OFFSETS:
            try:
                self.command(harness.build_teleport([round(shrine[0] + dx, 2), round(shrine[1] + dz, 2)], None))
                return
            except ToolError as error:
                refusal = error
        raise _Failure("unexpected", f"every teleport near the shrine was refused: {refusal}")

    def fight(self) -> None:
        if self.played:
            state = self.last_state
            self.kite = kite_heading(self.kite, state["player"]["position"], self.kite_from, state["shrine"])
            self.kite_from = list(state["player"]["position"])
            self.press([f"leftstick_{name}" for name in self.kite], FIGHT_HOLD_MS)
            return
        result = self.command(harness.build_kill_enemies("bosses"))
        if not result.get("killed"):
            self.refused("kill_enemies bosses found no boss to kill")

    def interact(self, kind: str) -> None:
        if self.played:
            self.press(["square"], MENU_HOLD_MS)
            self.driver.sleep(0.5)
            self.refused(f"Square at the shrine did not {kind.replace('_', ' ')}")
            return
        result = self.command(harness.build_interact(None, None, False))
        if not result.get("interacted"):
            self.refused(f"interact refused: {result.get('reason', 'no reason given')}")

    def refused(self, detail: str) -> None:
        self.attempts += 1
        if self.attempts >= MAX_ATTEMPTS:
            raise _Failure("unexpected", f"{detail} {MAX_ATTEMPTS} times in a row")

    def upgrade(self) -> None:
        index = self.policy.index(self.taken)
        if self.played:
            for name in ["up"] * OFFER_SLOTS + ["down"] * index + ["cross"]:
                self.press([name], MENU_HOLD_MS)
        else:
            try:
                self.command(harness.build_dismiss_levelup(index))
            except ToolError:
                index = 0
                self.command(harness.build_dismiss_levelup(0))
        self.driver.sleep(0.1)
        if self.read_state()["phase"] == PHASE_UPGRADE:
            self.refused("the level-up panel stayed open after the choice")
            return
        self.taken += 1
        self.stages[-1]["upgrades"].append(index)

    def finish(self, failure: _Failure | None) -> dict:
        request = self.request
        game_assisted = None
        if failure is None or failure.cause != "error":
            try:
                game_assisted = self.read_state().get("assisted")
            except ToolError:
                game_assisted = None
        if failure is None and self.played and game_assisted is not False:
            seen = (
                "reports assisted: true, so this run is not a played route"
                if game_assisted
                else "did not report assisted, so this run cannot be confirmed as a played route"
            )
            failure = _Failure("assisted", f"the game {seen}")
        recovery = None
        if failure is not None:
            self.try_shot("failure")
            recovery = self.recover()
        reached = self.stages[-1]["stage"] if self.stages else None
        return {
            "ok": failure is None,
            "mode": request.mode,
            "route": request.route,
            "character": request.character,
            "tier": request.tier,
            "displayed_tier": request.tier + 1,
            "first_stage": request.first_stage,
            "last_stage": request.last_stage,
            "stage_reached": reached,
            "cause": failure.cause if failure else None,
            "detail": failure.detail if failure else None,
            "seconds": round(self.driver.clock() - self.started, 2),
            "stages": self.stages,
            "evidence": self.setup_evidence,
            "assisted_commands": self.commands,
            "unlock_checks_bypassed": not self.played,
            "game_assisted": game_assisted,
            "recovery": recovery,
        }

    def try_shot(self, label: str) -> None:
        try:
            self.shot(label)
        except Exception:
            pass

    def run(self) -> dict:
        failure = None
        self.started = self.driver.clock()
        try:
            self.start()
            for stage in range(self.request.first_stage, self.request.last_stage + 1):
                self.play_stage(stage)
        except _Failure as error:
            failure = error
        except ToolError as error:
            failure = _Failure("error", str(error))
        except Exception as error:
            failure = _Failure("error", f"{type(error).__name__}: {error}")
        return self.finish(failure)


def play(request: RouteRequest, driver: Driver) -> dict:
    """Play a checked request and return the per-stage outcomes; a failure is a result with cause and recovery, not an exception."""
    if request.mode == "assisted" and driver.command is None:
        raise ToolError("assisted mode needs the harness command channel")
    return _Run(request, driver).run()
