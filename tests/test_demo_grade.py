"""Grader gate for demo rebuild loop. No torch."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from demo_level import _fix_layout, grade_layout  # noqa: E402
from train.graph import expand_graph  # noqa: E402


def _hub() -> dict:
    return {
        "rooms": [
            {"id": "start", "role": "start", "w": 256, "h": 256, "floor": 0},
            {"id": "hub", "role": "hub", "w": 384, "h": 384, "floor": 0},
            {"id": "key", "role": "key", "w": 192, "h": 192, "floor": 0},
            {"id": "arena", "role": "arena", "w": 384, "h": 256, "floor": 48},
            {"id": "exit", "role": "exit", "w": 256, "h": 192, "floor": 48},
        ],
        "links": [
            {"a": "start", "b": "hub", "kind": "door"},
            {"a": "hub", "b": "key", "kind": "door"},
            {"a": "hub", "b": "arena", "kind": "door", "lock": "yellow"},
            {"a": "arena", "b": "exit", "kind": "corridor"},
        ],
        "things": [
            {"type": "Player1Start", "room": "start"},
            {"type": "YellowCard", "room": "key"},
            {"type": "Imp", "room": "arena"},
        ],
    }


def test_grader_marks_hub_fixture_playable():
    layout = expand_graph(_hub(), name="hub")
    grade = grade_layout(layout)
    assert grade["playable_ok"]
    assert grade["checks"]["hub_return"] == 1


def test_fix_layout_keeps_a_playable_map():
    graph = _hub()
    layout = expand_graph(graph, name="hub")
    graph2, layout2, grade, repairs = _fix_layout(graph, layout)
    assert grade["playable_ok"]
    assert layout2["rooms"]
    assert isinstance(repairs, list)
