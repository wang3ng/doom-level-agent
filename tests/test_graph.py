"""Graph coerce and grid packer. No torch."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import check_hub_return  # noqa: E402
from pipeline.hull_gate import audit_report  # noqa: E402
from pipeline.validate import validate_layout  # noqa: E402
from train.graph import coerce_graph, expand_graph  # noqa: E402


def _hub_graph() -> dict:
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
            {"a": "hub", "b": "arena", "kind": "ladder", "lock": "yellow"},
            {"a": "arena", "b": "exit", "kind": "corridor"},
        ],
        "things": [
            {"type": "Player1Start", "room": "start"},
            {"type": "YellowCard", "room": "key"},
            {"type": "Imp", "room": "arena"},
        ],
    }


def test_coerce_drops_unknown_enums():
    graph = coerce_graph(_hub_graph())
    kinds = {link["kind"] for link in graph["links"]}
    assert "ladder" not in kinds
    assert "lift" in kinds or "door" in kinds
    locked = [link for link in graph["links"] if link.get("lock") == "yellow"]
    assert locked and locked[0]["kind"] in {"door", "lift"}


def test_packer_emits_a_hull_legal_map():
    layout = expand_graph(_hub_graph(), name="hub_pack")
    assert validate_layout(layout) == []
    assert any(conn.get("kind") == "lift" for conn in layout["connections"])
    assert any(thing["type"] == "Shotgun" for thing in layout["things"])
    assert any(thing["type"] == "ExitSwitch" for thing in layout["things"])
    report = audit_report(layout)
    assert report["ok"], report["issues"]
    hub = check_hub_return(layout)
    assert hub["pass"], hub["detail"]


def test_lock_on_the_key_room_is_moved_to_the_hub():
    graph = _hub_graph()
    graph["links"] = [
        {"a": "start", "b": "hub", "kind": "door"},
        {"a": "hub", "b": "key", "kind": "door"},
        {"a": "key", "b": "arena", "kind": "door", "lock": "yellow"},
        {"a": "arena", "b": "exit", "kind": "corridor"},
    ]
    layout = expand_graph(graph, name="hub_return")
    assert validate_layout(layout) == []
    locked = [conn for conn in layout["connections"] if conn.get("lock")]
    assert locked and "hub" in {locked[0]["a"], locked[0]["b"]}
    hub = check_hub_return(layout)
    assert hub["pass"], hub["detail"]
    report = audit_report(layout)
    assert report["ok"], report["issues"]
