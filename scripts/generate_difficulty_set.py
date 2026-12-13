#!/usr/bin/env python3
"""Sample three hull-playable maps whose combat density is easy, medium, and hard.

The graph student has no skill flags. Each brief asks for a different fight.
If the packed monster counts are not strictly increasing, arena things are
replaced so the three WADs stay distinct, then the hull gate is checked again.
"""

from __future__ import annotations

import json
import site
import sys
from pathlib import Path

sys.path.insert(0, site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from critic.layers import layered_metrics  # noqa: E402
from demo_level import build_playable, grade_layout  # noqa: E402
from pipeline.hull_gate import assert_hull_ok  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402

MONSTERS = ("Zombieman", "ShotgunGuy", "Imp")
BRIEFS = (
    (
        "easy",
        "Easy night shift: bright locker start with a shotgun and no monsters in that room, "
        "a short choke, a hub, a yellow key alcove, a yellow-locked arena with one zombieman, "
        "and a quiet exit switch. No imps.",
        ("Zombieman",),
    ),
    (
        "medium",
        "Medium boiler house: tool-room start with a shotgun, a door, a hub, a yellow key alcove, "
        "a yellow-locked arena with two imps, and an exit switch. No monsters before the shotgun.",
        ("Imp", "Imp"),
    ),
    (
        "hard",
        "Hard slag foundry: open start with a shotgun, a hub, a red key alcove, "
        "a red-locked arena with two shotgun guys and three imps, and an exit switch. "
        "No monsters before the shotgun.",
        ("ShotgunGuy", "ShotgunGuy", "Imp", "Imp", "Imp"),
    ),
)


def _monster_counts(layout: dict) -> dict[str, int]:
    counts = {name: 0 for name in MONSTERS}
    for thing in layout.get("things") or []:
        kind = thing.get("type")
        if kind in counts:
            counts[kind] += 1
    return counts


def _weight(counts: dict[str, int]) -> int:
    return counts["Zombieman"] + 2 * counts["ShotgunGuy"] + 3 * counts["Imp"]


def _arena(layout: dict) -> dict:
    rooms = layout.get("rooms") or []
    for room in rooms:
        if room.get("role") == "arena":
            return room
    for room in rooms:
        if room.get("role") not in {"start", "exit"}:
            return room
    return rooms[-1]


def _stamp(layout: dict, kinds: tuple[str, ...]) -> None:
    room = _arena(layout)
    kept = [thing for thing in layout.get("things") or [] if thing.get("type") not in MONSTERS]
    x0, y0, w, h = int(room["x"]), int(room["y"]), int(room["w"]), int(room["h"])
    for i, kind in enumerate(kinds):
        kept.append(
            {
                "type": kind,
                "x": min(x0 + 48 + (i % 4) * 32, x0 + w - 16),
                "y": min(y0 + 48 + (i // 4) * 32, y0 + h - 16),
                "angle": 180,
            }
        )
    layout["things"] = kept


def main() -> int:
    layouts_dir = ROOT / "data" / "layouts"
    maps_dir = ROOT / "data" / "maps"
    rows = []
    for slug, brief, target in BRIEFS:
        print(f"=== {slug} ===", flush=True)
        result = build_playable(brief, attempts=8, local_only=True)
        if result["source"] != "student":
            print(f"{slug}: student produced no playable sample", file=sys.stderr)
            return 1
        layout = result["layout"]
        before = _monster_counts(layout)
        stamped = False
        layout["name"] = f"diff_{slug}"
        layout["brief"] = brief
        if not rows or _weight(_monster_counts(layout)) <= _weight(rows[-1]["monsters"]):
            _stamp(layout, target)
            stamped = True
            grade = grade_layout(layout)
            if not grade["playable_ok"]:
                print(f"{slug}: stamped layout failed the grader", file=sys.stderr)
                return 1
        else:
            grade = result["grader"]
        assert_hull_ok(layout)
        out_json = layouts_dir / f"diff_{slug}.json"
        out_wad = maps_dir / f"diff_{slug}.wad"
        out_json.write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
        build_map(layout, out_wad)
        counts = _monster_counts(layout)
        row = {
            "id": f"diff_{slug}",
            "source": result["source"],
            "attempt": result["attempt"],
            "stamped": stamped,
            "monsters_before": before,
            "monsters": counts,
            "headline": grade["headline"],
            "playable_ok": grade["playable_ok"],
            "checks": f"{grade['n_pass']}/{grade['n_checks']}",
        }
        rows.append(row)
        print(json.dumps(row), flush=True)
    weights = [_weight(row["monsters"]) for row in rows]
    if weights != sorted(weights) or len(set(weights)) < 3:
        print(f"difficulty weights did not increase: {weights}", file=sys.stderr)
        return 1
    report = ROOT / "data" / "maps" / "difficulty_set.json"
    report.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {report}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
