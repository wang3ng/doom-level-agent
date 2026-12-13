"""R2–R4: local one-fault fixes, accept/reject driver, fake reviser."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics, repair_faults, trajectory_report  # noqa: E402
from pipeline.hull_gate import audit_report  # noqa: E402
from pipeline.repair import apply_local_fix  # noqa: E402
from pipeline.repair_loop import run_repair  # noqa: E402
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


def _key_fixed(layout: dict) -> dict:
    fixed = copy.deepcopy(layout)
    for thing in fixed["things"]:
        if thing.get("type") == "YellowCard":
            thing["x"], thing["y"] = 400, 128  # hub
    return fixed


def test_local_use_lift_clears_tall_step():
    broken = mutate(load_templates()[0], "tall_step")
    metrics = layered_metrics(broken)
    faults = repair_faults(metrics)
    assert faults and faults[0]["fix"] == "use_lift"
    fixed, status = apply_local_fix(broken, faults[0])
    assert status == "applied" and fixed is not None
    assert trajectory_report(fixed)["checks"]["lift_or_step_ok"]["pass"] is True
    assert audit_report(fixed)["ok"]


def test_local_shift_prop_clears_midline():
    broken = mutate(load_templates()[0], "midline_prop")
    metrics = layered_metrics(broken)
    faults = repair_faults(metrics)
    assert faults and faults[0]["fix"] == "shift_prop_off_portal"
    fixed, status = apply_local_fix(broken, faults[0])
    assert status == "applied" and fixed is not None
    after = layered_metrics(fixed)
    codes = [i.get("code") for i in after["playable"]["issues"]]
    assert "PROP_ON_PORTAL_MIDLINE" not in codes or after["playable"]["ok"]


def test_run_repair_local_clears_tall_step():
    broken = mutate(load_templates()[0], "tall_step")
    repaired, trace = run_repair(broken, "tall step brief", rounds=4, local_only=True)
    assert trajectory_report(repaired)["checks"]["lift_or_step_ok"]["pass"] is True
    assert trace["accepted_count"] >= 1
    assert any(r["mode"] == "local" and r["accepted"] for r in trace["rounds"])


def test_fake_reviser_clears_key_behind():
    broken = _key_behind_playable_hull()
    assert layered_metrics(broken)["playable"]["ok"]
    assert layered_metrics(broken)["trajectory"]["checks"]["key_before_lock"]["pass"] is False
    good = _key_fixed(broken)

    def reviser(layout, brief, fault):
        assert fault.get("fix") == "move_key_before_lock"
        return copy.deepcopy(good)

    repaired, trace = run_repair(broken, "key brief", rounds=4, reviser=reviser)
    assert layered_metrics(repaired)["trajectory"]["checks"]["key_before_lock"]["pass"] is True
    assert any(r["mode"] == "model" and r["accepted"] for r in trace["rounds"])


def test_fake_reviser_hull_break_is_rejected():
    broken = _key_behind_playable_hull()
    assert layered_metrics(broken)["playable"]["ok"]

    def reviser(layout, brief, fault):
        bad = copy.deepcopy(layout)
        if len(bad.get("rooms") or []) >= 2:
            bad["rooms"][1]["x"] = bad["rooms"][0]["x"]
            bad["rooms"][1]["y"] = bad["rooms"][0]["y"]
        return bad

    repaired, trace = run_repair(broken, "key brief", rounds=2, reviser=reviser)
    assert layered_metrics(repaired)["playable"]["ok"]
    assert any(r.get("rejected_reason") == "playable_regression" for r in trace["rounds"])
    assert layered_metrics(repaired)["trajectory"]["checks"]["key_before_lock"]["pass"] is False
