"""Layout validation against JSON Schema + simple playability checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "configs" / "schema" / "layout.schema.json"


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_layout(layout: dict[str, Any]) -> list[str]:
    """Return a list of error strings (empty if OK)."""
    errors: list[str] = []
    if jsonschema is not None:
        validator = jsonschema.Draft202012Validator(load_schema())
        for e in sorted(validator.iter_errors(layout), key=lambda x: list(x.path)):
            errors.append(e.message)
    else:
        for key in ("name", "rooms", "connections", "things"):
            if key not in layout:
                errors.append(f"missing required key: {key}")

    room_ids = {r.get("id") for r in layout.get("rooms", [])}
    if len(room_ids) != len(layout.get("rooms", [])):
        errors.append("duplicate room ids")

    for c in layout.get("connections", []):
        if c.get("a") not in room_ids or c.get("b") not in room_ids:
            errors.append(f"connection references unknown room: {c}")

    starts = [t for t in layout.get("things", []) if t.get("type") == "Player1Start"]
    if len(starts) != 1:
        errors.append(f"expected exactly one Player1Start, found {len(starts)}")

    key_colors = {
        "BlueCard": "blue",
        "YellowCard": "yellow",
        "RedCard": "red",
    }
    present = {
        key_colors[t["type"]]
        for t in layout.get("things", [])
        if t.get("type") in key_colors
    }
    for c in layout.get("connections", []):
        lock = c.get("lock")
        if lock and lock not in present:
            errors.append(f"connection {c.get('a')}->{c.get('b')} locks with {lock} but no matching key thing")

    # Geometry: room / closet AABB overlaps (hull gate also checks; fail early here).
    try:
        from pipeline.hull_gate import check_layout_overlaps

        for iss in check_layout_overlaps(layout):
            errors.append(str(iss))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"overlap check failed: {exc}")

    errors.extend(_validate_critical_path(layout, room_ids))
    errors.extend(_validate_triggers(layout, room_ids))

    return errors


def _validate_critical_path(layout: dict[str, Any], room_ids: set[Any]) -> list[str]:
    """Optional never sole bridge between consecutive plot nodes."""
    cp = layout.get("critical_path")
    if not cp:
        return []
    errors: list[str] = []
    nodes = cp.get("nodes") or []
    plot_ids = [n.get("id") for n in nodes if n.get("id")]
    for nid in plot_ids:
        if nid not in room_ids:
            errors.append(f"critical_path node references unknown room: {nid}")
    optional = cp.get("optional") or []
    optional_rooms = {o.get("room") for o in optional if o.get("room")}
    for o in optional:
        if o.get("room") and o["room"] not in room_ids:
            errors.append(f"critical_path optional room unknown: {o.get('room')}")
        if o.get("attach_after") and o["attach_after"] not in room_ids:
            errors.append(f"critical_path attach_after unknown: {o.get('attach_after')}")

    if len(plot_ids) < 2:
        return errors

    adj: dict[str, set[str]] = {r: set() for r in room_ids if r}
    for c in layout.get("connections", []):
        a, b = c.get("a"), c.get("b")
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)

    def reachable(src: str, dst: str, *, blocked: set[str]) -> bool:
        if src == dst:
            return True
        seen = {src}
        stack = [src]
        while stack:
            u = stack.pop()
            for v in adj.get(u, ()):
                if v in blocked or v in seen:
                    continue
                if v == dst:
                    return True
                seen.add(v)
                stack.append(v)
        return False

    for i in range(len(plot_ids) - 1):
        a, b = plot_ids[i], plot_ids[i + 1]
        if a not in room_ids or b not in room_ids:
            continue
        if not reachable(a, b, blocked=optional_rooms):
            errors.append(
                f"critical_path optional rooms are the sole bridge between plot nodes {a}→{b}"
            )
    return errors


def _validate_triggers(layout: dict[str, Any], room_ids: set[Any]) -> list[str]:
    errors: list[str] = []
    for tr in layout.get("triggers") or []:
        room = tr.get("at_room")
        if room and room not in room_ids:
            errors.append(f"trigger {tr.get('id')} at_room unknown: {room}")
        if tr.get("kind") == "switch":
            opens = tr.get("opens") or ""
            if ":" in opens:
                a, b = opens.split(":", 1)
                if a not in room_ids or b not in room_ids:
                    errors.append(f"trigger {tr.get('id')} opens unknown connection {opens}")
    return errors


def connectivity_ok(layout: dict[str, Any]) -> bool:
    """Undirected BFS over room connection graph."""
    rooms = [r["id"] for r in layout.get("rooms", [])]
    if not rooms:
        return False
    adj: dict[str, set[str]] = {r: set() for r in rooms}
    for c in layout.get("connections", []):
        a, b = c["a"], c["b"]
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)
    start = rooms[0]
    seen = {start}
    stack = [start]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return len(seen) == len(rooms)
