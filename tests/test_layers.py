"""Trajectory checks and the layered playable/trajectory/design headline."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.bands import BAND_CRITERIA, design_bands  # noqa: E402
from critic.layers import layered_metrics, trajectory_report  # noqa: E402
from critic.scorer import score_layout  # noqa: E402


def _load(name: str) -> dict:
    return json.loads((ROOT / "data" / "layouts" / name).read_text(encoding="utf-8"))


def _rect(rid: str, x: int, y: int, w: int = 256, h: int = 256, **extra) -> dict:
    room = {
        "id": rid,
        "x": x,
        "y": y,
        "w": w,
        "h": h,
        "floor_height": 0,
        "ceiling_height": 128,
    }
    room.update(extra)
    return room


def test_key_behind_its_lock_fails():
    layout = {
        "name": "key_behind",
        "rooms": [
            _rect("start", 0, 0),
            _rect("gate", 320, 0),
            _rect("vault", 640, 0),
        ],
        "connections": [
            {"a": "start", "b": "gate", "kind": "corridor", "width": 64},
            {"a": "gate", "b": "vault", "kind": "door", "lock": "yellow", "width": 64},
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "YellowCard", "x": 700, "y": 128},
            {"type": "ExitSwitch", "x": 800, "y": 128},
        ],
        "objective_room": "vault",
    }
    checks = trajectory_report(layout)["checks"]
    assert checks["key_before_lock"]["pass"] is False
    assert checks["key_before_lock"]["code"] == "KEY_BEHIND_LOCK"
    assert checks["key_before_lock"]["fix"] == "move_key_before_lock"


def test_tall_step_requires_lift():
    rooms = [_rect("lo", 0, 0), _rect("hi", 320, 0, floor_height=40)]
    things = [
        {"type": "Player1Start", "x": 64, "y": 128},
        {"type": "Shotgun", "x": 128, "y": 128},
    ]
    corridor = {
        "name": "step",
        "rooms": rooms,
        "connections": [{"a": "lo", "b": "hi", "kind": "corridor", "width": 64}],
        "things": things,
    }
    lift = copy.deepcopy(corridor)
    lift["connections"][0]["kind"] = "lift"
    assert trajectory_report(corridor)["checks"]["lift_or_step_ok"]["pass"] is False
    assert trajectory_report(corridor)["checks"]["lift_or_step_ok"]["code"] == "STEP_TOO_TALL"
    assert trajectory_report(lift)["checks"]["lift_or_step_ok"]["pass"] is True


def test_landmark_on_portal_midline_fails():
    layout = {
        "name": "midline",
        "rooms": [_rect("start", 0, 0), _rect("arena", 320, 0, role="arena")],
        "connections": [{"a": "start", "b": "arena", "kind": "corridor", "width": 64}],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "Shotgun", "x": 96, "y": 128},
        ],
        "props": [
            {
                "type": "cover_block",
                "x": 240,
                "y": 112,
                "w": 32,
                "h": 32,
                "floor_raise": 40,
                "in_room": "start",
            }
        ],
    }
    bad = trajectory_report(layout)["checks"]["landmark_clearance"]
    assert bad["pass"] is False
    assert bad["code"] == "LANDMARK_ON_MIDLINE"
    assert bad["fix"] == "shift_prop_off_portal"

    clear = copy.deepcopy(layout)
    clear["props"][0]["x"] = 16
    clear["props"][0]["y"] = 16
    assert trajectory_report(clear)["checks"]["landmark_clearance"]["pass"] is True


def test_early_combat_cap_and_weapon_before_peak():
    early = {
        "name": "early",
        "rooms": [_rect("start", 0, 0, role="start"), _rect("armory", 320, 0, role="teach")],
        "connections": [{"a": "start", "b": "armory", "kind": "corridor", "width": 64}],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 64},
            {"type": "Zombieman", "x": 80, "y": 180},
            {"type": "Zombieman", "x": 140, "y": 180},
            {"type": "Shotgun", "x": 400, "y": 128},
        ],
    }
    cap = trajectory_report(early)["checks"]["early_combat_cap"]
    assert cap["pass"] is False
    assert cap["code"] == "EARLY_COMBAT"

    late_gun = {
        "name": "late_gun",
        "rooms": [_rect("start", 0, 0, role="start"), _rect("arena", 320, 0, role="arena")],
        "connections": [{"a": "start", "b": "arena", "kind": "corridor", "width": 64}],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "Shotgun", "x": 400, "y": 128},
        ],
    }
    weapon = trajectory_report(late_gun)["checks"]["weapon_before_peak"]
    assert weapon["pass"] is False
    assert weapon["code"] == "WEAPON_AFTER_PEAK"


def test_hub_skip_fails_and_brine_returns():
    skipped = {
        "name": "skip_hub",
        "rooms": [
            _rect("start", 0, 0, role="start"),
            _rect("hub", 0, 320, role="hub"),
            _rect("key_room", 320, 0, role="key"),
            _rect("arena", 640, 0, role="arena"),
        ],
        "connections": [
            {"a": "start", "b": "hub", "kind": "corridor", "width": 64},
            {"a": "start", "b": "key_room", "kind": "corridor", "width": 64},
            {"a": "key_room", "b": "arena", "kind": "door", "lock": "blue", "width": 64},
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "BlueCard", "x": 400, "y": 128},
            {"type": "Shotgun", "x": 96, "y": 128},
        ],
    }
    hub = trajectory_report(skipped)["checks"]["hub_return"]
    assert hub["pass"] is False
    assert hub["code"] == "HUB_SKIPPED"
    assert hub["fix"] == "route_key_through_hub"

    brine = trajectory_report(_load("brine_pump_station.json"))
    assert brine["checks"]["hub_return"]["pass"] is True
    assert brine["checks"]["key_before_lock"]["pass"] is True
    assert brine["checks"]["path_reaches_exit"]["pass"] is True
    assert brine["checks"]["weapon_before_peak"]["pass"] is True
    assert brine["checks"]["lift_or_step_ok"]["pass"] is True
    assert brine["checks"]["early_combat_cap"]["pass"] is True
    # Peek cover 48u off the lane clears the 32u axis check.
    assert brine["checks"]["landmark_clearance"]["pass"] is True
    assert brine["n_pass"] == 7
    assert brine["score"] == 5.0


def test_shipped_maps_trajectory_snapshot():
    nuclear = trajectory_report(_load("nuclear_plant_v0.json"))
    assert nuclear["checks"]["path_reaches_exit"]["pass"] is True
    assert nuclear["checks"]["key_before_lock"]["pass"] is True
    assert nuclear["checks"]["hub_return"]["pass"] is True
    assert nuclear["checks"]["lift_or_step_ok"]["pass"] is True
    assert nuclear["checks"]["landmark_clearance"]["pass"] is True
    # Maze zombies are optional, so they do not count as early combat.
    assert nuclear["checks"]["early_combat_cap"]["pass"] is True
    assert nuclear["n_pass"] == 7

    two = trajectory_report(_load("proto_two_rooms.json"))
    assert two["checks"]["path_reaches_exit"]["pass"] is False
    assert two["n_pass"] == 6


def test_design_bands_ignore_room_count_and_vision():
    layout = _load("brine_pump_station.json")
    report = design_bands(layout)
    assert list(report["bands"]) == list(BAND_CRITERIA)
    assert all(value in (0, 1, 2) for value in report["bands"].values())
    assert report["score"] == round(5.0 * sum(report["bands"].values()) / 12, 3)
    # A copy with one extra empty room must not rescale the bands via the rubric's step.
    grown = copy.deepcopy(layout)
    grown["rooms"].append(
        {
            "id": "unused_nook",
            "x": 1600,
            "y": 1600,
            "w": 128,
            "h": 128,
            "role": "optional",
        }
    )
    assert design_bands(grown)["bands"]["introduction"] == report["bands"]["introduction"]


def test_headline_uses_bands_and_collapses_when_unplayable():
    layout = _load("proto_two_rooms.json")
    report = score_layout(layout)
    metrics = layered_metrics(layout, design_report=report)
    assert metrics["playable"]["score"] == 5
    assert metrics["playable"]["ok"] is True
    design = metrics["design"]["score"]
    traj = metrics["trajectory"]["score"]
    assert design == design_bands(layout)["score"]
    assert metrics["design"]["rubric_score"] == report["summary"]["rubric_overall"]
    assert metrics["design"]["calibration"] == "bands-v1"
    assert metrics["headline"] == round(0.65 * traj + 0.35 * design, 3)

    blocked = copy.deepcopy(layout)
    start = blocked["rooms"][0]
    blocked.setdefault("props", []).append(
        {
            "type": "cover_block",
            "x": start["x"] + start["w"] - 16,
            "y": start["y"] + start["h"] // 2 - 16,
            "w": 32,
            "h": 32,
            "floor_raise": 40,
            "in_room": start["id"],
        }
    )
    blocked_report = score_layout(blocked)
    blocked_metrics = layered_metrics(blocked, design_report=blocked_report)
    assert blocked_report["summary"]["overall"] == 0.0
    assert blocked_report["summary"]["rubric_overall"] is not None
    assert blocked_metrics["playable"]["score"] == 0
    assert blocked_metrics["headline"] == 0.0
    assert blocked_metrics["design"]["score"] == design_bands(blocked)["score"]
    assert blocked_metrics["design"]["rubric_score"] == blocked_report["summary"]["rubric_overall"]


if __name__ == "__main__":
    test_key_behind_its_lock_fails()
    test_tall_step_requires_lift()
    test_landmark_on_portal_midline_fails()
    test_early_combat_cap_and_weapon_before_peak()
    test_hub_skip_fails_and_brine_returns()
    test_shipped_maps_trajectory_snapshot()
    test_design_bands_ignore_room_count_and_vision()
    test_headline_uses_bands_and_collapses_when_unplayable()
    print("ok")
