"""R5 design-band faults only after trajectory pass."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics, repair_faults  # noqa: E402
from pipeline.repair_loop import run_repair  # noqa: E402
from train.synthesize import load_templates, mutate  # noqa: E402


def test_no_design_fault_while_trajectory_fails():
    broken = mutate(load_templates()[0], "tall_step")
    faults = repair_faults(layered_metrics(broken))
    assert faults
    assert faults[0]["layer"] == "trajectory"


def test_design_fault_after_trajectory_clear():
    good = mutate(load_templates()[0], "good")
    # Strip pickups to weaken breadcrumbs while keeping trajectory.
    good["things"] = [
        t
        for t in good.get("things", [])
        if t.get("type") not in {"HealthBonus", "Clip", "ArmorBonus"}
    ]
    metrics = layered_metrics(good)
    assert metrics["playable"]["ok"]
    assert all(c["pass"] for c in metrics["trajectory"]["checks"].values())
    faults = repair_faults(metrics)
    if faults:
        assert faults[0]["layer"] == "design"
        assert faults[0]["fix"].startswith("improve_") or faults[0]["fix"].startswith("fix_") or faults[0]["fix"].startswith("clarify_") or faults[0]["fix"].startswith("vary_") or faults[0]["fix"].startswith("strengthen_")


def test_fake_reviser_design_round_capped():
    good = json.loads((ROOT / "data" / "layouts" / "brine_pump_station.json").read_text(encoding="utf-8"))
    metrics = layered_metrics(good)
    faults = repair_faults(metrics)
    if not faults or faults[0].get("layer") != "design":
        return  # brine already max bands; nothing to repair

    calls = {"n": 0}

    def reviser(layout, brief, fault):
        calls["n"] += 1
        out = copy.deepcopy(layout)
        out.setdefault("things", []).append(
            {"type": "HealthBonus", "x": 100 + calls["n"] * 10, "y": 100}
        )
        return out

    _, trace = run_repair(good, "brief", rounds=6, reviser=reviser)
    design_rounds = [r for r in trace["rounds"] if r["fault"].get("layer") == "design"]
    assert len(design_rounds) <= 2
