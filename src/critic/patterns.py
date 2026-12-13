"""Cheap layout pattern tags + one-per-pattern archive writes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data" / "archive"

PATTERN_NAMES = ("key_loop", "lift", "closet", "l_hub", "nukage")


def tag_patterns(layout: dict[str, Any]) -> set[str]:
    tags: set[str] = set()
    conns = layout.get("connections") or []
    if any(c.get("lock") for c in conns):
        tags.add("key_loop")
    if any(c.get("kind") == "lift" for c in conns):
        tags.add("lift")
    if layout.get("closets"):
        tags.add("closet")
    rooms = layout.get("rooms") or []
    if any(r.get("shape") == "L" or r.get("role") == "hub" for r in rooms):
        if any(r.get("role") == "hub" for r in rooms):
            tags.add("l_hub")
        if any(r.get("shape") == "L" for r in rooms):
            tags.add("l_hub")
    flats = [str(r.get("floor_flat") or "") for r in rooms]
    walls = [str(r.get("wall_texture") or "") for r in rooms]
    if any("NUKAGE" in f.upper() for f in flats) or any("SLIME" in w.upper() for w in walls):
        tags.add("nukage")
    return tags


def archive_layout(layout: dict[str, Any], *, root: Path | None = None) -> list[str]:
    """Write layout once per newly seen pattern under data/archive/<pattern>/."""
    root = root or ARCHIVE
    written: list[str] = []
    name = str(layout.get("name") or "layout").replace("/", "_")[:64]
    for pattern in sorted(tag_patterns(layout)):
        folder = root / pattern
        folder.mkdir(parents=True, exist_ok=True)
        keep = folder / ".gitkeep"
        if not keep.exists():
            keep.write_text("", encoding="utf-8")
        # One layout per pattern: skip if folder already has a JSON besides this name
        existing = [p for p in folder.glob("*.json") if p.stem != name]
        target = folder / f"{name}.json"
        if existing and not target.exists():
            continue
        target.write_text(json.dumps(layout, indent=2), encoding="utf-8")
        written.append(pattern)
    return written
