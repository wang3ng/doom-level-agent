"""Build labeled layouts by editing the two playtested templates.

The 30B teacher is not on this machine. These edits are the stand-in that
gives the grader both passing maps and maps with one known fault.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = (
    ROOT / "data" / "layouts" / "brine_pump_station.json",
    ROOT / "data" / "layouts" / "nuclear_plant_v0.json",
)

MODES = (
    "good",
    "key_behind",
    "tall_step",
    "early_combat",
    "midline_prop",
    "no_exit",
)

KEY_TYPES = ("BlueCard", "YellowCard", "RedCard")


def load_templates() -> list[dict[str, Any]]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in TEMPLATES]


def _role(layout: dict[str, Any], role: str) -> dict[str, Any]:
    for room in layout["rooms"]:
        if room.get("role") == role:
            return room
    raise KeyError(role)


def _put(thing: dict[str, Any], room: dict[str, Any], dx: int, dy: int) -> None:
    thing["x"] = int(room["x"]) + dx
    thing["y"] = int(room["y"]) + dy


def mutate_layout(
    template: dict[str, Any],
    *,
    brief: dict[str, str],
    mode: str,
    index: int,
) -> dict[str, Any]:
    layout = copy.deepcopy(template)
    layout["name"] = f"{brief['id']}-{mode}-{index}"[:64]
    layout["theme"] = brief["theme"]
    layout["brief"] = brief["text"]
    start = _role(layout, "start")
    arena = _role(layout, "arena")

    if mode == "good":
        for room in layout["rooms"]:
            room["light"] = max(0, min(255, int(room.get("light", 160)) + (index % 5) - 2))
        return layout

    if mode == "key_behind":
        moved = False
        for thing in layout["things"]:
            if thing.get("type") in KEY_TYPES:
                _put(thing, arena, 48, 48)
                moved = True
        if not moved:
            layout["things"].append({"type": "YellowCard", "x": arena["x"] + 48, "y": arena["y"] + 48, "angle": 0})
        return layout

    if mode == "tall_step":
        arena["floor_height"] = int(arena.get("floor_height", 0)) + 48
        rooms = {room["id"]: room for room in layout["rooms"]}
        for conn in layout["connections"]:
            left, right = rooms.get(conn["a"]), rooms.get(conn["b"])
            if not left or not right:
                continue
            delta = abs(int(left.get("floor_height", 0)) - int(right.get("floor_height", 0)))
            if delta > 24:
                conn["kind"] = "corridor"
                conn.pop("lock", None)
        return layout

    if mode == "early_combat":
        for thing in layout["things"]:
            if thing.get("type") == "Shotgun":
                _put(thing, arena, 64, 64)
        layout["things"].append({"type": "Zombieman", "x": start["x"] + 48, "y": start["y"] + 48, "angle": 180})
        layout["things"].append({"type": "Zombieman", "x": start["x"] + 80, "y": start["y"] + 80, "angle": 180})
        return layout

    if mode == "midline_prop":
        layout.setdefault("props", []).append(
            {
                "type": "cover_block",
                "x": int(start["x"]) + int(start["w"]) - 16,
                "y": int(start["y"]) + int(start["h"]) // 2 - 16,
                "w": 32,
                "h": 32,
                "floor_raise": 40,
                "in_room": start["id"],
            }
        )
        return layout

    if mode == "no_exit":
        layout["things"] = [thing for thing in layout["things"] if thing.get("type") != "ExitSwitch"]
        layout.pop("objective_room", None)
        return layout

    raise ValueError(mode)


def repair_layout(layout: dict[str, Any], mode: str) -> dict[str, Any] | None:
    """Local fix for the two faults the plan repairs without a model."""
    if mode not in {"tall_step", "midline_prop"}:
        return None
    out = copy.deepcopy(layout)
    if mode == "tall_step":
        rooms = {room["id"]: room for room in out["rooms"]}
        for conn in out["connections"]:
            left, right = rooms.get(conn["a"]), rooms.get(conn["b"])
            if not left or not right:
                continue
            delta = abs(int(left.get("floor_height", 0)) - int(right.get("floor_height", 0)))
            if delta > 24:
                conn["kind"] = "lift"
        out["name"] = (out["name"] + "-fix")[:64]
        return out
    props = list(out.get("props") or [])
    if not props:
        return None
    out["props"] = props[:-1]
    out["name"] = (out["name"] + "-fix")[:64]
    return out


def compact_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Drop prose so a 0.6B context can hold the geometry."""
    room_keys = (
        "id", "x", "y", "w", "h", "floor_height", "ceiling_height", "light",
        "role", "shape", "wing_side", "wing_w", "wing_h",
        "floor_flat", "ceil_flat", "wall_texture",
    )
    rooms = []
    for room in layout.get("rooms", []):
        rooms.append({key: room[key] for key in room_keys if key in room})
    conns = []
    for conn in layout.get("connections", []):
        item = {key: conn[key] for key in ("a", "b", "kind", "width", "lock") if key in conn}
        conns.append(item)
    things = [
        {key: thing[key] for key in ("type", "x", "y", "angle") if key in thing}
        for thing in layout.get("things", [])
    ]
    props = [
        {key: prop[key] for key in ("type", "x", "y", "w", "h", "floor_raise", "in_room") if key in prop}
        for prop in layout.get("props", [])
    ]
    closets = []
    for closet in layout.get("closets", []):
        closets.append(
            {
                key: closet[key]
                for key in ("id", "attach_room", "side", "w", "h", "gap", "monsters")
                if key in closet
            }
        )
    out: dict[str, Any] = {
        "name": layout.get("name"),
        "theme": layout.get("theme"),
        "objective_room": layout.get("objective_room"),
        "rooms": rooms,
        "connections": conns,
        "things": things,
    }
    if props:
        out["props"] = props
    if closets:
        out["closets"] = closets
    return out
