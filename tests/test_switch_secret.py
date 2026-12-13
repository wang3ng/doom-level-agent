"""Switch bars and secret use-closets build into UDMF."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline.hull_gate import audit_report  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402
from udmf.writer import layout_to_udmf  # noqa: E402


def _rect(rid: str, x: int, y: int, **extra) -> dict:
    room = {"id": rid, "x": x, "y": y, "w": 256, "h": 256, "floor_height": 0, "ceiling_height": 128}
    room.update(extra)
    return room


def test_switch_and_secret_map_builds():
    layout = {
        "name": "switch_secret",
        "objective_room": "exit",
        "critical_path": {
            "nodes": [
                {"id": "start", "role": "start"},
                {"id": "hub", "role": "hub"},
                {"id": "exit", "role": "exit"},
            ],
            "optional": [{"attach_after": "hub", "room": "cache"}],
        },
        "rooms": [
            _rect("start", 0, 0, role="start"),
            _rect("hub", 320, 0, role="hub"),
            _rect("exit", 640, 0, role="exit"),
            _rect("cache", 320, -320, role="secret"),
        ],
        "connections": [
            {"a": "start", "b": "hub", "kind": "corridor", "width": 64},
            {"a": "hub", "b": "exit", "kind": "corridor", "width": 64},
            {"a": "hub", "b": "cache", "kind": "door", "width": 64},
        ],
        "triggers": [
            {
                "id": "cache_sw",
                "kind": "switch",
                "at_room": "hub",
                "x": 400,
                "y": 48,
                "opens": "hub:cache",
            },
            {"id": "cache_secret", "kind": "secret", "at_room": "cache"},
        ],
        "closets": [
            {
                "id": "ambush",
                "attach_room": "hub",
                "side": "north",
                "w": 96,
                "h": 96,
                "trigger": "use",
                "monsters": [{"type": "Imp", "dx": 40, "dy": 40}],
            }
        ],
        "things": [
            {"type": "Player1Start", "x": 64, "y": 128},
            {"type": "Shotgun", "x": 96, "y": 128},
            {"type": "ExitSwitch", "x": 720, "y": 128},
        ],
    }
    text = layout_to_udmf(layout)
    assert "switches=" in text
    assert "SW1BRCOM" in text
    assert "special = 9" in text or "secrets=" in text
    assert "playeruse" in text
    out = ROOT / "data" / "maps" / "_switch_secret_test.wad"
    build_map(layout, out)
    assert out.exists()
    assert audit_report(layout)["ok"]
