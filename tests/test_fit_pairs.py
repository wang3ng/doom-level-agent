"""Critic reads the graph. Generator keeps hull passes. Watcher gates the second round."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.fit_lora import pairs  # noqa: E402


def _load_watch():
    spec = importlib.util.spec_from_file_location("train_watch", ROOT / "scripts" / "train_watch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(**over):
    row = {
        "split": "train",
        "text": "pump at night",
        "playable": 1,
        "playable_ok": True,
        "generator_ok": False,
        "trajectory_score": 3,
        "design_score": 2,
        "headline": 2.5,
        "trajectory_checks": {"hub_return": 1, "path_reaches_exit": 1},
        "graph": {"rooms": [{"id": "start", "role": "start"}], "links": [], "things": []},
    }
    row.update(over)
    return row


def test_critic_reads_the_graph_and_generator_keeps_hull_passes():
    row = _row()
    critic = pairs([row], "critic")
    gen = pairs([row], "generator")
    assert "Graph:" in critic[0][0]
    assert "Layout:" not in critic[0][0]
    assert "pump at night" in gen[0][0]
    assert pairs([_row(playable_ok=False)], "generator") == []
    assert pairs([_row(playable_ok=False)], "critic")


def test_second_round_needs_four_parses_and_two_playable():
    watch = _load_watch()
    rows = [{"parsed": True, "playable_ok": i < 2} for i in range(8)]
    assert watch.second_round_allowed({"rows": rows})
    assert not watch.second_round_allowed({"rows": [{"parsed": False, "playable_ok": False}] * 8})
    thin = [{"parsed": True, "playable_ok": True}] * 3
    thin += [{"parsed": False, "playable_ok": False}] * 5
    assert not watch.second_round_allowed({"rows": thin})
