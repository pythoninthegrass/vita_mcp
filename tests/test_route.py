import dataclasses
import pytest
from fake_route_game import RUN, TITLE, FakeRouteGame
from mcp.server.mcpserver.exceptions import ToolError
from pathlib import Path
from vita_mcp import route


@pytest.fixture
def evidence(tmp_path: Path) -> Path:
    path = tmp_path / "evidence"
    path.mkdir()
    return path


def make(evidence: Path, **options: object) -> FakeRouteGame:
    return FakeRouteGame(evidence, **options)


def request(**overrides: object) -> route.RouteRequest:
    arguments = {"route": "forest", "character": "Sir Oofie", "tier": 0}
    arguments.update(overrides)
    return route.plan(**arguments)


def snapshot(**overrides: object) -> dict:
    state = {
        "screen": RUN,
        "phase": 0,
        "tick": 100,
        "player": {"position": [0.0, 0.0]},
        "tier": 0,
        "stage": 0,
        "character": "Sir Oofie",
        "health": 100,
        "bossSpawned": False,
        "bossDefeated": False,
        "portalOpen": False,
        "finalArena": False,
        "shrine": [20.0, 0.0],
        "assisted": False,
    }
    state.update(overrides)
    return state


def test_plan_normalizes_the_request() -> None:
    planned = route.plan("Forest", "  sir_oofie ", 1, 0, None, "played")
    assert planned.route == "forest"
    assert planned.character == "Sir Oofie"
    assert (planned.tier, planned.first_stage, planned.last_stage) == (1, 0, 1)
    assert route.plan("forest", "cl-4nk", 2, 1, 2, "assisted").character == "CL4NK"


@pytest.mark.parametrize("name", ["desert", "graveyard", "Desert"])
def test_plan_reports_the_missing_maps(name: str) -> None:
    with pytest.raises(ToolError, match=f"{name.lower()}.*missing from the preview.*Forest map only"):
        request(route=name)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"route": "swamp"}, "unknown route 'swamp'"),
        ({"character": "Tony"}, "unknown character 'Tony'.*Sir Oofie, Fox, CL4NK"),
        ({"tier": 3}, "tier must be 0 to 2"),
        ({"tier": -1}, "tier must be 0 to 2"),
        ({"tier": True}, "tier must be 0 to 2"),
        ({"tier": 1, "last_stage": 2}, "last_stage must be 0 to 1"),
        ({"tier": 1, "first_stage": 1, "last_stage": 0}, "first_stage must not be above last_stage"),
        ({"first_stage": -1}, "first_stage must be 0 to 0"),
        ({"tier": 1, "first_stage": 1}, "played mode starts at stage 0"),
        ({"mode": "both"}, "mode must be played or assisted"),
        ({"stage_seconds": 0}, "stage_seconds"),
        ({"max_seconds": 4000}, "max_seconds"),
        ({"max_seconds": 10, "stage_seconds": 60}, "stage_seconds must not exceed max_seconds"),
        ({"upgrades": []}, "upgrades must list"),
        ({"upgrades": [0, -1]}, "upgrades must list"),
    ],
)
def test_plan_rejects_unsupported_requests(overrides: dict, message: str) -> None:
    with pytest.raises(ToolError, match=message):
        request(**overrides)


def test_plan_allows_a_later_first_stage_when_assisted() -> None:
    assert request(tier=2, first_stage=2, mode="assisted").first_stage == 2


ARENA = {"tier": 2, "stage": 2, "finalArena": True, "bossSpawned": True}
DEFEATED = {"bossSpawned": True, "bossDefeated": True, "portalOpen": True}


@pytest.mark.parametrize(
    ("state", "stage", "kind"),
    [
        (snapshot(phase=2), 0, "dead"),
        (snapshot(phase=1), 0, "upgrade"),
        (snapshot(screen=3), 0, "unexpected"),
        (snapshot(phase=3), 0, "unexpected"),
        (snapshot(), 0, "approach"),
        (snapshot(player={"position": [18.0, 0.0]}), 0, "summon"),
        (snapshot(bossSpawned=True), 0, "fight"),
        (snapshot(bossSpawned=True, bossDefeated=True), 0, "stage_complete"),
        (snapshot(tier=1, **DEFEATED), 0, "approach"),
        (snapshot(tier=1, player={"position": [17.0, 2.0]}, **DEFEATED), 0, "portal"),
        (snapshot(tier=1, stage=1), 0, "stage_complete"),
        (snapshot(tier=2, stage=2), 2, "approach"),
        (snapshot(tier=2, stage=2, player={"position": [19.0, 0.0]}), 2, "enter_final"),
        (snapshot(**ARENA), 2, "fight"),
        (snapshot(**{**ARENA, **DEFEATED}), 2, "approach"),
        (snapshot(player={"position": [20.0, 1.0]}, **{**ARENA, **DEFEATED}), 2, "exit"),
        (snapshot(tier=2, stage=2, phase=3, finalArena=True), 2, "stage_complete"),
    ],
)
def test_select_step_follows_the_stage_flow(state: dict, stage: int, kind: str) -> None:
    assert route.select_step(state, stage).kind == kind


def test_select_step_a_dead_player_beats_every_other_signal() -> None:
    state = snapshot(phase=2, bossSpawned=True, bossDefeated=True, portalOpen=True, tier=1)
    assert route.select_step(state, 0).kind == "dead"


@pytest.mark.parametrize(
    ("dx", "dz", "expected"),
    [
        (10, 0, ["right"]),
        (-10, 1, ["left"]),
        (0, 10, ["down"]),
        (1, -10, ["up"]),
        (5, 5, ["right", "down"]),
        (-4, -5, ["left", "up"]),
        (0, 0, []),
    ],
)
def test_direction_uses_full_deflection_sticks(dx: float, dz: float, expected: list[str]) -> None:
    assert route.direction(dx, dz) == expected


def test_upgrade_policy_cycles_deterministically() -> None:
    policy = route.UpgradePolicy((2, 0, 1))
    assert [policy.index(n) for n in range(5)] == [2, 0, 1, 2, 0]
    assert route.UpgradePolicy((0,)).index(7) == 0


def test_stuck_detector_waits_for_the_window() -> None:
    detector = route.StuckDetector(window=5.0, min_move=1.0)
    assert detector.observe(0.0, [3.0, 3.0], 10, True) == "ok"
    assert detector.observe(4.9, [3.0, 3.0], 400, True) == "ok"
    assert detector.observe(5.1, [3.0, 3.0], 410, True) == "stuck"


def test_stuck_detector_resets_when_the_player_moves() -> None:
    detector = route.StuckDetector(window=5.0, min_move=1.0)
    detector.observe(0.0, [0.0, 0.0], 10, True)
    assert detector.observe(4.0, [3.0, 0.0], 300, True) == "ok"
    assert detector.observe(8.0, [3.2, 0.0], 600, True) == "ok"
    assert detector.observe(9.5, [3.2, 0.0], 700, True) == "stuck"


def test_stuck_detector_ignores_standing_still_when_no_motion_was_asked() -> None:
    detector = route.StuckDetector(window=5.0, min_move=1.0)
    detector.observe(0.0, [0.0, 0.0], 10, False)
    assert detector.observe(30.0, [0.0, 0.0], 2000, False) == "ok"


def test_stuck_detector_reports_a_frozen_game() -> None:
    detector = route.StuckDetector(window=5.0, min_move=1.0)
    detector.observe(0.0, [0.0, 0.0], 10, False)
    assert detector.observe(5.5, [0.0, 0.0], 10, False) == "frozen"


def test_detour_alternates_perpendiculars_then_reverses() -> None:
    assert route.detour(0, ["right"]) == ["up"]
    assert route.detour(1, ["right"]) == ["down"]
    assert route.detour(2, ["right"]) == ["left"]
    assert route.detour(0, ["down"]) == ["right"]
    assert route.detour(0, ["right", "down"]) == ["up", "right"]


def test_kite_heads_away_from_the_shrine_first() -> None:
    assert route.kite_heading(None, [16.0, 0.0], None, [20.0, 0.0]) == ["left"]
    assert route.kite_heading(None, [20.0, 6.0], None, [20.0, 0.0]) == ["down"]
    assert route.kite_heading(None, [20.0, 0.0], None, [20.0, 0.0]) == ["down"]


def test_kite_keeps_its_heading_while_the_player_moves() -> None:
    assert route.kite_heading(["left"], [14.0, 0.0], [16.0, 0.0], [20.0, 0.0]) == ["left"]


def test_kite_turns_a_quarter_when_the_player_is_blocked() -> None:
    assert route.kite_heading(["left"], [2.0, 0.0], [2.1, 0.0], [20.0, 0.0]) == ["down"]
    assert route.kite_heading(["up", "left"], [2.0, 0.0], [2.0, 0.0], [20.0, 0.0]) == ["left", "down"]


def test_played_fight_kites_away_from_the_shrine(evidence: Path) -> None:
    game = make(evidence, fight_seconds=8.0)
    result = run_played(game)
    assert result["ok"] and game.distance() > 20.0


def run_played(game: FakeRouteGame, **overrides: object) -> dict:
    return route.play(request(**overrides), game.driver())


def test_played_tier_one_route_uses_only_input_and_state(evidence: Path) -> None:
    game = make(evidence)
    result = run_played(game)
    assert result["ok"] is True and result["mode"] == "played"
    assert result["stage_reached"] == 0 and result["cause"] is None
    assert result["assisted_commands"] == []
    assert result["unlock_checks_bypassed"] is False
    assert result["game_assisted"] is False
    assert game.commands == []
    stage = result["stages"][0]
    assert stage["stage"] == 0 and stage["outcome"] == "completed" and stage["seconds"] > 0
    assert stage["evidence"] and all(Path(path).is_file() for path in stage["evidence"])
    assert result["seconds"] >= stage["seconds"]


def test_played_route_never_has_a_command_channel(evidence: Path) -> None:
    game = make(evidence)
    driver = game.driver()
    assert driver.command is None
    result = route.play(request(), driver)
    assert result["ok"]


def test_played_route_navigates_the_character_screen_to_the_request(evidence: Path) -> None:
    game = make(evidence, fight_seconds=1.0)
    result = run_played(game, character="CL4NK", tier=1, last_stage=0)
    assert result["ok"]
    assert (game.character, game.tier) == ("CL4NK", 1)
    assert [buttons for buttons, _ in game.presses[:1]] == [["cross"]]


def test_played_two_stage_route_takes_the_portal(evidence: Path) -> None:
    game = make(evidence)
    result = run_played(game, tier=1)
    assert result["ok"] and result["stage_reached"] == 1
    assert [stage["stage"] for stage in result["stages"]] == [0, 1]
    assert all(stage["outcome"] == "completed" for stage in result["stages"])


def test_played_tier_three_route_enters_the_final_arena_and_exits(evidence: Path) -> None:
    game = make(evidence)
    result = run_played(game, tier=2)
    assert result["ok"] and result["stage_reached"] == 2
    assert game.final_arena and game.phase == 3
    assert [stage["outcome"] for stage in result["stages"]] == ["completed"] * 3
    assert result["game_assisted"] is False


def test_played_route_stops_at_the_requested_last_stage(evidence: Path) -> None:
    game = make(evidence)
    result = run_played(game, tier=2, last_stage=0)
    assert result["ok"] and len(result["stages"]) == 1
    assert game.stage == 1


def test_played_route_chooses_upgrades_with_the_dpad(evidence: Path) -> None:
    game = make(evidence, level_ups=[1.0, 3.0], fight_seconds=12.0)
    result = run_played(game, upgrades=[2, 0])
    assert result["ok"]
    assert game.chosen == [2, 0]
    assert result["stages"][0]["upgrades"] == [2, 0]
    assert game.commands == []


def test_the_level_up_cursor_is_reset_before_each_choice(evidence: Path) -> None:
    game = make(evidence, level_ups=[1.0, 3.0], fight_seconds=12.0, persist_cursor=True)
    run_played(game, upgrades=[2, 0])
    assert game.chosen == [2, 0]


@pytest.mark.parametrize("mode", ["played", "assisted"])
def test_a_refused_interaction_ends_the_route_after_a_few_tries(evidence: Path, mode: str) -> None:
    game = make(evidence, refuse_interact=True)
    result = route.play(request(mode=mode), game.driver(assisted=mode == "assisted"))
    assert result["ok"] is False and result["cause"] == "unexpected"
    assert f"{route.MAX_ATTEMPTS} times in a row" in result["detail"]
    assert result["recovery"]["recovered"] is True


def test_played_death_reports_the_stage_and_recovers_to_the_title(evidence: Path) -> None:
    game = make(evidence, die_at=8.0, fight_seconds=60.0)
    result = run_played(game)
    assert result["ok"] is False and result["cause"] == "death"
    assert result["stage_reached"] == 0
    assert result["stages"][-1]["outcome"] == "failed"
    assert result["recovery"] == {"recovered": True, "screen": "title", "presses": 1}
    assert game.screen == TITLE
    assert result["stages"][-1]["evidence"]


def test_death_on_a_later_stage_reports_that_stage(evidence: Path) -> None:
    game = make(evidence, die_at=30.0, fight_seconds=6.0)
    result = run_played(game, tier=2)
    assert result["cause"] == "death" and result["stage_reached"] >= 1
    assert result["stages"][0]["outcome"] == "completed"


def test_recovery_never_presses_start_on_the_title(evidence: Path) -> None:
    game = make(evidence, die_at=2.0, fight_seconds=60.0)
    run_played(game)
    starts = [buttons for buttons, _ in game.presses if buttons == ["start"]]
    assert len(starts) == 1


def test_a_wall_ends_the_route_as_stuck_after_the_detours(evidence: Path) -> None:
    game = make(evidence, wall_x=10.0)
    result = run_played(game, stuck_window=3.0)
    assert result["ok"] is False and result["cause"] == "stuck"
    assert result["stage_reached"] == 0
    assert result["recovery"]["recovered"] is True
    assert "detours" in result["detail"]


def test_a_detour_gets_around_a_wall_with_a_gap(evidence: Path) -> None:
    game = make(evidence, wall_x=10.0, wall_gap_z=-3.0)
    result = run_played(game, stuck_window=3.0)
    assert result["ok"] is True, result


def test_a_long_fight_times_out_per_stage(evidence: Path) -> None:
    game = make(evidence, fight_seconds=10_000.0)
    result = run_played(game, stage_seconds=30.0, max_seconds=120.0)
    assert result["ok"] is False and result["cause"] == "timeout"
    assert result["stage_reached"] == 0 and "stage" in result["detail"]
    assert result["recovery"]["recovered"] is True


def test_the_total_cap_ends_a_multi_stage_route(evidence: Path) -> None:
    game = make(evidence, fight_seconds=40.0)
    result = run_played(game, tier=2, stage_seconds=100.0, max_seconds=130.0)
    assert result["ok"] is False and result["cause"] == "timeout"
    assert "route" in result["detail"]


def test_a_locked_tier_is_reported_not_worked_around(evidence: Path) -> None:
    game = make(evidence, unlocked_tiers={0})
    result = run_played(game, tier=1, last_stage=0)
    assert result["ok"] is False and result["cause"] == "locked"
    assert "tier 1" in result["detail"] and "Tier 2" in result["detail"]
    assert result["stages"] == []
    assert game.commands == []
    assert result["recovery"]["recovered"] is True and game.screen == TITLE


def test_an_unowned_character_is_reported_as_locked(evidence: Path) -> None:
    game = make(evidence, cl4nk_owned=False)
    result = run_played(game, character="CL4NK")
    assert result["cause"] == "locked" and "CL4NK" in result["detail"]


def test_a_menu_that_picks_the_wrong_character_is_unexpected(evidence: Path) -> None:
    game = make(evidence, stuck_cursor=True)
    result = run_played(game, character="Fox")
    assert result["ok"] is False and result["cause"] == "unexpected"
    assert "Fox" in result["detail"] and "Sir Oofie" in result["detail"]
    assert result["recovery"]["recovered"] is True


def test_a_run_that_reports_assisted_is_a_violation_not_a_pass(evidence: Path) -> None:
    game = make(evidence, leak_assisted=True)
    result = run_played(game)
    assert result["ok"] is False and result["cause"] == "assisted"
    assert result["game_assisted"] is True
    assert "not a played route" in result["detail"]
    assert result["stages"][0]["outcome"] == "completed"


def test_recovery_failure_is_reported_with_a_relaunch_hint(evidence: Path) -> None:
    game = make(evidence, die_at=2.0, fight_seconds=60.0, start_broken=True)
    result = run_played(game)
    assert result["cause"] == "death"
    assert result["recovery"]["recovered"] is False
    assert "launch" in result["recovery"]["hint"]
    assert result["recovery"]["presses"] <= route.RECOVERY_PRESSES


def test_a_state_failure_is_reported_as_an_error_and_still_recovers(evidence: Path) -> None:
    game = make(evidence)
    original = game.state
    calls = {"n": 0}

    def flaky() -> dict:
        calls["n"] += 1
        if calls["n"] == 12:
            raise ToolError("state: no answer in 10.0 s")
        return original()

    result = route.play(request(), dataclasses.replace(game.driver(), state=flaky))
    assert result["cause"] == "error" and "no answer" in result["detail"]
    assert result["recovery"]["recovered"] is True


def test_cancelling_stops_the_route_and_recovers(evidence: Path) -> None:
    game = make(evidence, fight_seconds=10_000.0)
    result = route.play(request(), game.driver(cancel_after=40))
    assert result["ok"] is False and result["cause"] == "cancelled"
    assert result["recovery"]["recovered"] is True


def test_a_route_from_an_unfinished_run_abandons_it_through_the_menus(evidence: Path) -> None:
    game = make(evidence)
    game.start_run("Fox", 0, 0)
    result = run_played(game)
    assert result["ok"] and game.commands == []


def test_a_route_reports_progress(evidence: Path) -> None:
    game = make(evidence)
    messages: list[str] = []
    route.play(request(), game.driver(progress=messages.append))
    assert messages and any("stage 0" in message for message in messages)


def run_assisted(game: FakeRouteGame, **overrides: object) -> dict:
    overrides.setdefault("mode", "assisted")
    return route.play(request(**overrides), game.driver(assisted=True))


def test_assisted_route_lists_every_command_and_says_it_bypassed_unlocks(evidence: Path) -> None:
    game = make(evidence, unlocked_tiers={0})
    result = run_assisted(game, tier=2, character="CL4NK")
    assert result["ok"] and result["mode"] == "assisted"
    assert result["unlock_checks_bypassed"] is True
    assert result["game_assisted"] is True
    verbs = [entry["command"] for entry in result["assisted_commands"]]
    assert verbs[0] == "load-level"
    assert set(verbs) <= {"load-level", "invulnerable", "teleport", "interact", "kill-enemies", "dismiss-levelup"}
    assert verbs == [payload["command"] for payload in game.commands]
    assert result["assisted_commands"][0]["character"] == "CL4NK"
    assert result["assisted_commands"][0]["tier"] == 2
    assert [stage["outcome"] for stage in result["stages"]] == ["completed"] * 3
    assert game.phase == 3


def test_assisted_route_makes_the_player_invulnerable_right_after_the_load(evidence: Path) -> None:
    game = make(evidence, die_at=3.0, fight_seconds=6.0)
    result = run_assisted(game, tier=1)
    assert result["ok"]
    assert [entry["command"] for entry in result["assisted_commands"][:2]] == ["load-level", "invulnerable"]


def test_assisted_route_can_start_at_a_later_stage(evidence: Path) -> None:
    game = make(evidence)
    result = run_assisted(game, tier=2, first_stage=2)
    assert result["ok"] and [stage["stage"] for stage in result["stages"]] == [2]
    assert game.commands[0]["stageIndex"] == 2


def test_assisted_route_falls_back_when_the_shrine_spot_is_refused(evidence: Path) -> None:
    game = make(evidence, refuse_teleport_on_shrine=True)
    result = run_assisted(game)
    assert result["ok"]
    teleports = [entry for entry in result["assisted_commands"] if entry["command"] == "teleport"]
    assert len(teleports) >= 2 and teleports[0]["ok"] is False and teleports[-1]["ok"] is True


def test_assisted_levelup_falls_back_to_the_first_offer(evidence: Path) -> None:
    game = make(evidence, level_ups=[0.5], fight_seconds=3.0, max_offer_index=0)
    result = run_assisted(game, upgrades=[2])
    assert result["ok"] and game.chosen == [0]
    dismissals = [entry for entry in result["assisted_commands"] if entry["command"] == "dismiss-levelup"]
    assert [entry["choice"] for entry in dismissals] == [2, 0]


def test_assisted_unsupported_load_is_an_error_cause_with_recovery(evidence: Path) -> None:
    game = make(evidence, unsupported_load=True)
    result = run_assisted(game)
    assert result["ok"] is False and result["cause"] == "error" and "unsupported" in result["detail"]
    assert result["assisted_commands"][0]["ok"] is False


def test_an_assisted_request_without_a_command_channel_is_refused(evidence: Path) -> None:
    game = make(evidence)
    with pytest.raises(ToolError, match="needs the harness command channel"):
        route.play(request(mode="assisted"), game.driver(assisted=False))
    assert game.presses == [] and game.state_calls == 0
