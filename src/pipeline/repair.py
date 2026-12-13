"""One-fault local repairs the grader already names (no model)."""

from __future__ import annotations

import copy
from typing import Any

from critic.layers import LANDMARK_CLEARANCE, STEP_MAX, _perp_clearance, _portal_midlines, _rooms

LOCAL_FIXES = frozenset({"use_lift", "shift_prop_off_portal"})
_SOLID = {"cover_block", "pillar"}


def apply_local_fix(
    layout: dict[str, Any], fault: dict[str, Any]
) -> tuple[dict[str, Any] | None, str]:
    """
    Apply at most one local edit for ``fault["fix"]``.

    Returns ``(new_layout, "applied")``, ``(None, "needs_model")``, or
    ``(None, "noop")`` when the fix class is local but nothing changed.
    """
    fix = fault.get("fix")
    if not fix:
        return None, "needs_model"
    if fix not in LOCAL_FIXES:
        return None, "needs_model"

    out = copy.deepcopy(layout)
    if fix == "use_lift":
        changed = _use_lift(out, fault)
    else:
        changed = _shift_prop_off_portal(out, fault)
    if not changed:
        return None, "noop"
    return out, "applied"


def apply_all_local_repairs(layout: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Batch lift + prop fixes (train/overnight compatibility)."""
    out = copy.deepcopy(layout)
    applied: list[str] = []
    if _use_lift(out, {"fix": "use_lift"}):
        applied.append("use_lift")
    if _shift_prop_off_portal(out, {"fix": "shift_prop_off_portal"}):
        applied.append("shift_prop_off_portal")
    return out, applied


def _use_lift(layout: dict[str, Any], fault: dict[str, Any]) -> bool:
    """Set every over-tall non-lift connection to kind=lift (one fix-class round)."""
    del fault  # room hint unused: clearing STEP_TOO_TALL needs all tall links
    rooms = _rooms(layout)
    changed = False
    for conn in layout.get("connections", []):
        a, b = rooms.get(conn.get("a")), rooms.get(conn.get("b"))
        if not a or not b:
            continue
        delta = abs(int(a.get("floor_height", 0)) - int(b.get("floor_height", 0)))
        if delta > STEP_MAX and conn.get("kind") != "lift":
            conn["kind"] = "lift"
            changed = True
    return changed


def _clamp_prop_to_room(prop: dict[str, Any], room: dict[str, Any]) -> None:
    w = int(prop.get("w", 32))
    h = int(prop.get("h", 32))
    x0, y0 = int(room["x"]), int(room["y"])
    x1, y1 = x0 + int(room["w"]), y0 + int(room["h"])
    prop["x"] = max(x0, min(int(prop["x"]), x1 - w))
    prop["y"] = max(y0, min(int(prop["y"]), y1 - h))


def _shift_prop_off_portal(layout: dict[str, Any], fault: dict[str, Any]) -> bool:
    lines = _portal_midlines(layout)
    if not lines:
        return False
    rooms = _rooms(layout)
    room_hint = fault.get("room")
    changed = False
    for prop in layout.get("props") or []:
        if prop.get("type") not in _SOLID:
            continue
        if room_hint and prop.get("in_room") and prop.get("in_room") != room_hint:
            continue
        for line in lines:
            dist = _perp_clearance(prop, line)
            if dist is None or dist >= LANDMARK_CLEARANCE:
                continue
            # Nudge perpendicular to the portal axis until clear or capped.
            for step in range(1, 8):
                delta = 32 * step
                trial = copy.deepcopy(prop)
                if line["axis"] == "h":
                    trial["y"] = int(prop["y"]) + delta
                else:
                    trial["x"] = int(prop["x"]) + delta
                room = rooms.get(trial.get("in_room") or room_hint)
                if room:
                    _clamp_prop_to_room(trial, room)
                if (_perp_clearance(trial, line) or 0) >= LANDMARK_CLEARANCE:
                    prop["x"], prop["y"] = trial["x"], trial["y"]
                    changed = True
                    break
            else:
                if line["axis"] == "h":
                    prop["y"] = int(prop["y"]) + 64
                else:
                    prop["x"] = int(prop["x"]) + 64
                room = rooms.get(prop.get("in_room") or room_hint)
                if room:
                    _clamp_prop_to_room(prop, room)
                changed = True
            if changed and room_hint:
                return True
            break
    return changed
