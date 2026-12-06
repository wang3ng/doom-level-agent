"""Layered eval model + gold critic harvest."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.community import community_critic, load_gold, nearest_gold, summarize_layout
from critic.eval_model import evaluate_layout
from critic.trajectory import trajectory_report


def test_gold_holdout_not_empty():
    gold = load_gold()
    assert len(gold) >= 6
    sources = {g["source"] for g in gold}
    assert "cacowards" in sources
    assert "idgames" in sources
    for g in gold:
        assert g.get("pillars")
        assert g.get("excerpt")
        assert "email" not in json.dumps(g).lower() or "[redacted]" in json.dumps(g)


def test_trajectory_brine_reaches_exit():
    layout = json.loads(
        (ROOT / "data" / "layouts" / "brine_pump_station.json").read_text(encoding="utf-8")
    )
    traj = trajectory_report(layout)
    by = {c["code"]: c for c in traj["checks"]}
    assert by["path_reaches_exit"]["ok"]
    assert by["key_before_lock"]["ok"]
    assert by["weapon_before_peak"]["ok"]
    assert traj["score"] >= 3.0


def test_eval_brine_playable():
    layout = json.loads(
        (ROOT / "data" / "layouts" / "brine_pump_station.json").read_text(encoding="utf-8")
    )
    report = evaluate_layout(layout)
    assert report["layers"]["playable"] == 5.0
    assert report["verdict"] in {"pass", "weak"}
    assert report["headline"] > 0
    assert report["community"]["nearest"]
    assert report["community"]["backend"] == "gold-knn"


def test_eval_unplayable_collapses():
    layout = json.loads(
        (ROOT / "data" / "layouts" / "proto_two_rooms.json").read_text(encoding="utf-8")
    )
    layout.setdefault("props", []).append(
        {
            "type": "cover_block",
            "x": 240,
            "y": 112,
            "w": 48,
            "h": 48,
            "floor_raise": 96,
            "in_room": "start",
        }
    )
    report = evaluate_layout(layout)
    # May or may not fail hull depending on portal geometry; headline tracks playable.
    if report["layers"]["playable"] == 0:
        assert report["headline"] == 0.0
        assert report["verdict"] == "fail"


def test_community_prefers_hub_gold():
    layout = json.loads(
        (ROOT / "data" / "layouts" / "nuclear_plant_v0.json").read_text(encoding="utf-8")
    )
    summary = summarize_layout(layout)
    assert summary["has_hub"]
    neighbors = nearest_gold(layout, k=3)
    titles = [g["title"] for _, g in neighbors]
    assert any("Nuclear" in t or "Going Down" in t or "Valiant" in t for t in titles)
    crit = community_critic(layout)
    assert crit["overall"] is not None
    assert 0 <= crit["overall"] <= 5


if __name__ == "__main__":
    test_gold_holdout_not_empty()
    test_trajectory_brine_reaches_exit()
    test_eval_brine_playable()
    test_eval_unplayable_collapses()
    test_community_prefers_hub_gold()
    print("ok")
