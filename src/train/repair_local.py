"""Local repairs the grader already names: tall floors become lifts, props leave the portal axis."""

from __future__ import annotations

import copy
from typing import Any

from critic.layers import LANDMARK_CLEARANCE, STEP_MAX, _perp_clearance, _portal_midlines, _rooms

_SOLID = {"cover_block", "pillar"}


def apply_local_repairs(layout: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = copy.deepcopy(layout)
    applied: list[str] = []
    if _use_lifts(out):
        applied.append("use_lift")
    if _shift_props(out):
        applied.append("shift_prop_off_portal")
    return out, applied


def _use_lifts(layout: dict[str, Any]) -> bool:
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


def _shift_props(layout: dict[str, Any]) -> bool:
    lines = _portal_midlines(layout)
    changed = False
    for prop in layout.get("props") or []:
        if prop.get("type") not in _SOLID:
            continue
        for line in lines:
            dist = _perp_clearance(prop, line)
            if dist is None or dist >= LANDMARK_CLEARANCE:
                continue
            if line["axis"] == "h":
                prop["y"] = int(prop["y"]) + 64
            else:
                prop["x"] = int(prop["x"]) + 64
            changed = True
            break
    return changed
