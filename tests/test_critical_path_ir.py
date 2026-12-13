"""Schema critical_path validation and expand_graph fill."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from path.critical_path import extract_critical_path_from_layout  # noqa: E402
from pipeline.validate import validate_layout  # noqa: E402
from train.graph import expand_graph  # noqa: E402


def _rect(rid: str, x: int, y: int, **extra) -> dict:
    room = {"id": rid, "x": x, "y": y, "w": 256, "h": 256, "floor_height": 0, "ceiling_height": 128}
    room.update(extra)
    return room


def test_optional_sole_bridge_fails_validate():
    layout = {
        "name": "bad_optional",
        "critical_path": {
            "nodes": [
                {"id": "start", "role": "start"},
                {"id": "exit", "role": "exit"},
            ],
            "optional": [{"attach_after": "start", "room": "wing"}],
        },
        "rooms": [_rect("start", 0, 0), _rect("wing", 320, 0), _rect("exit", 640, 0)],
        "connections": [
            {"a": "start", "b": "wing", "kind": "corridor", "width": 64},
            {"a": "wing", "b": "exit", "kind": "corridor", "width": 64},
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "ExitSwitch", "x": 720, "y": 128},
        ],
    }
    errs = validate_layout(layout)
    assert any("sole bridge" in e for e in errs)


def test_explicit_critical_path_preferred():
    layout = {
        "name": "explicit",
        "critical_path": {
            "nodes": [
                {"id": "start", "role": "start"},
                {"id": "hub", "role": "hub"},
                {"id": "exit", "role": "exit"},
            ],
            "optional": [],
        },
        "rooms": [_rect("start", 0, 0), _rect("hub", 320, 0), _rect("exit", 640, 0)],
        "connections": [
            {"a": "start", "b": "hub", "kind": "corridor", "width": 64},
            {"a": "hub", "b": "exit", "kind": "corridor", "width": 64},
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "ExitSwitch", "x": 720, "y": 128},
        ],
    }
    report = extract_critical_path_from_layout(layout)
    assert report["ok"]
    assert report["source"] == "layout_critical_path"
    assert report["path_rooms"] == ["start", "hub", "exit"]


def test_expand_graph_fills_critical_path():
    graph = {
        "rooms": [
            {"id": "start", "role": "start", "w": 256, "h": 256, "floor": 0},
            {"id": "hub", "role": "hub", "w": 320, "h": 320, "floor": 0},
            {"id": "key", "role": "key", "w": 192, "h": 192, "floor": 0},
            {"id": "arena", "role": "arena", "w": 320, "h": 256, "floor": 0},
            {"id": "exit", "role": "exit", "w": 256, "h": 192, "floor": 0},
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
            {"type": "ExitSwitch", "room": "exit"},
        ],
    }
    layout = expand_graph(graph, name="cp")
    assert "critical_path" in layout
    assert layout["critical_path"]["nodes"]
    ids = [n["id"] for n in layout["critical_path"]["nodes"]]
    assert "start" in ids and "exit" in ids
