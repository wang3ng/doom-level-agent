"""Template mutations of the shipped layouts, for critic negatives and two seeds."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from critic.layers import KEY_TYPES, _bfs, _portal_midlines, _rooms, _thing_sites

ROOT = Path(__file__).resolve().parents[2]
MODES = ("good", "key_behind", "tall_step", "early_combat", "midline_prop", "no_exit")
_KEY_THING = {color: thing for thing, color in KEY_TYPES.items()}


def load_templates() -> list[dict[str, Any]]:
    paths = [
        ROOT / "data" / "layouts" / "brine_pump_station.json",
        ROOT / "data" / "layouts" / "nuclear_plant_v0.json",
    ]
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def _center(room: dict[str, Any]) -> tuple[int, int]:
    return int(room["x"] + room["w"] / 2), int(room["y"] + room["h"] / 2)


def _player_room(layout: dict[str, Any]) -> dict[str, Any] | None:
    rooms = _rooms(layout)
    sites = _thing_sites(layout)
    for i, thing in enumerate(layout.get("things", [])):
        if thing.get("type") == "Player1Start" and sites.get(i) in rooms:
            return rooms[sites[i]]
    return next(iter(rooms.values()), None)


def _move_key_behind(layout: dict[str, Any]) -> None:
    rooms = _rooms(layout)
    sites = _thing_sites(layout)
    for conn in layout.get("connections", []):
        color = conn.get("lock")
        if not color or color not in _KEY_THING:
            continue
        reachable = set(_bfs(layout, blocked_locks={color}))
        dest_id = conn.get("b") if conn.get("b") not in reachable else conn.get("a")
        if dest_id not in rooms or dest_id in reachable:
            continue
        dest = rooms[dest_id]
        cx, cy = _center(dest)
        for i, thing in enumerate(layout.get("things", [])):
            if thing.get("type") != _KEY_THING[color]:
                continue
            if sites.get(i) in reachable:
                thing["x"], thing["y"] = cx, cy
                return


def _tall_step(layout: dict[str, Any]) -> None:
    rooms = _rooms(layout)
    for conn in layout.get("connections", []):
        if conn.get("kind") == "lift":
            continue
        room = rooms.get(conn.get("b"))
        if not room:
            continue
        room["floor_height"] = int(room.get("floor_height", 0)) + 48
        ceil = int(room.get("ceiling_height", 128))
        if ceil < room["floor_height"] + 64:
            room["ceiling_height"] = room["floor_height"] + 96
        conn["kind"] = "corridor"
        return


def _early_combat(layout: dict[str, Any]) -> None:
    start = _player_room(layout)
    if not start:
        return
    rooms = list(_rooms(layout).values())
    later = rooms[-1]
    lx, ly = _center(later)
    for thing in layout.get("things", []):
        if thing.get("type") == "Shotgun":
            thing["x"], thing["y"] = lx, ly
    sx, sy = int(start["x"] + 48), int(start["y"] + 48)
    for i in range(3):
        layout.setdefault("things", []).append(
            {"type": "Zombieman", "x": sx + i * 24, "y": sy, "angle": 0}
        )


def _midline_prop(layout: dict[str, Any]) -> None:
    lines = _portal_midlines(layout)
    if not lines:
        return
    line = lines[0]
    if line["axis"] == "h":
        x = int((line["along0"] + line["along1"]) / 2) - 16
        y = int(line["cross"]) - 16
    else:
        x = int(line["cross"]) - 16
        y = int((line["along0"] + line["along1"]) / 2) - 16
    layout.setdefault("props", []).append(
        {"type": "cover_block", "x": x, "y": y, "w": 32, "h": 32, "floor_raise": 32}
    )


def _no_exit(layout: dict[str, Any]) -> None:
    layout["things"] = [t for t in layout.get("things", []) if t.get("type") != "ExitSwitch"]


_APPLY = {
    "good": lambda _layout: None,
    "key_behind": _move_key_behind,
    "tall_step": _tall_step,
    "early_combat": _early_combat,
    "midline_prop": _midline_prop,
    "no_exit": _no_exit,
}


def mutate(layout: dict[str, Any], mode: str) -> dict[str, Any]:
    if mode not in _APPLY:
        raise ValueError(mode)
    out = copy.deepcopy(layout)
    out["name"] = f"{layout.get('name', 'layout')}_{mode}"
    _APPLY[mode](out)
    return out


def template_jobs() -> list[dict[str, Any]]:
    """One mutated layout per template and mode. brief_id is the layout name."""
    jobs = []
    for layout in load_templates():
        for mode in MODES:
            jobs.append(
                {
                    "brief_id": str(layout.get("name")),
                    "split": "train",
                    "mode": mode,
                    "source": "template",
                    "text": str(layout.get("brief") or layout.get("name")),
                    "layout": mutate(layout, mode),
                }
            )
    return jobs
