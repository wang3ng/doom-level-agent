"""R1: repair_faults ordering — hull first, else first trajectory miss."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics, repair_faults  # noqa: E402
from train.synthesize import load_templates, mutate  # noqa: E402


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


def _key_behind_playable_hull() -> dict:
    """Key is behind a lock, but spawn→exit does not need that lock (hull OK)."""
    return {
        "name": "key_behind_side",
        "rooms": [
            _rect("start", 0, 0),
            _rect("hub", 320, 0, role="hub"),
            _rect("exit", 640, 0, role="exit"),
            _rect("vault", 320, 320),
        ],
        "connections": [
            {"a": "start", "b": "hub", "kind": "corridor", "width": 64},
            {"a": "hub", "b": "exit", "kind": "corridor", "width": 64},
            {"a": "hub", "b": "vault", "kind": "door", "lock": "yellow", "width": 64},
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "YellowCard", "x": 400, "y": 400},
            {"type": "ExitSwitch", "x": 720, "y": 128},
            {"type": "Shotgun", "x": 128, "y": 128},
        ],
        "objective_room": "exit",
    }


def test_tall_step_fault_is_use_lift():
    layout = mutate(load_templates()[0], "tall_step")
    metrics = layered_metrics(layout)
    assert metrics["playable"]["ok"]
    faults = repair_faults(metrics)
    assert len(faults) == 1
    assert faults[0]["layer"] == "trajectory"
    assert faults[0]["fix"] == "use_lift"
    assert faults[0]["name"] == "lift_or_step_ok"


def test_key_behind_fault_is_move_key():
    layout = _key_behind_playable_hull()
    metrics = layered_metrics(layout)
    assert metrics["playable"]["ok"]
    faults = repair_faults(metrics)
    assert len(faults) == 1
    assert faults[0]["layer"] == "trajectory"
    assert faults[0]["fix"] == "move_key_before_lock"
    assert faults[0]["name"] == "key_before_lock"


def test_midline_prop_hull_names_shift():
    layout = mutate(load_templates()[0], "midline_prop")
    metrics = layered_metrics(layout)
    faults = repair_faults(metrics)
    assert faults
    assert faults[0]["layer"] == "playable"
    assert faults[0]["fix"] == "shift_prop_off_portal"
    assert faults[0]["code"] == "PROP_ON_PORTAL_MIDLINE"


def test_good_layout_has_no_faults():
    layout = mutate(load_templates()[0], "good")
    metrics = layered_metrics(layout)
    assert metrics["playable"]["ok"]
    assert repair_faults(metrics) == []
