#!/usr/bin/env python3
"""Pack layouts, graphs, and grader cards into web/data/showcase.json for the demo site."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402
from train.briefs import HOLDOUT, TRAIN  # noqa: E402
from train.graph import layout_to_graph  # noqa: E402

LAYOUTS = ROOT / "data" / "layouts"
OUT = ROOT / "web" / "data" / "showcase.json"
WEB_MAPS = ROOT / "web" / "maps"
CHECK_ORDER = (
    "path_reaches_exit",
    "key_before_lock",
    "weapon_before_peak",
    "early_combat_cap",
    "lift_or_step_ok",
    "hub_return",
    "landmark_clearance",
)
CHECK_BLURB = {
    "path_reaches_exit": "A key-aware walk from the player start reaches the exit switch.",
    "key_before_lock": "The matching key card is reachable before the locked door is needed.",
    "weapon_before_peak": "A weapon appears before the densest combat room.",
    "early_combat_cap": "At most light opposition before the start-room shotgun.",
    "lift_or_step_ok": "Floor jumps above 24 units use a lift, not a silent tall step.",
    "hub_return": "After the key, the player returns through a hub before the lock.",
    "landmark_clearance": "Props stay at least 32 units off a portal mid-axis.",
}


def _compact_layout(layout: dict) -> dict:
    rooms = [
        {
            "id": room["id"],
            "role": room.get("role"),
            "x": room["x"],
            "y": room["y"],
            "w": room["w"],
            "h": room["h"],
            "floor_height": room.get("floor_height", 0),
            "light": room.get("light", 160),
        }
        for room in layout.get("rooms") or []
    ]
    connections = [
        {
            "a": conn["a"],
            "b": conn["b"],
            "kind": conn.get("kind", "corridor"),
            "lock": conn.get("lock"),
            "width": conn.get("width", 64),
        }
        for conn in layout.get("connections") or []
    ]
    things = [
        {"type": thing["type"], "x": thing["x"], "y": thing["y"]}
        for thing in layout.get("things") or []
    ]
    return {
        "name": layout.get("name"),
        "brief": layout.get("brief"),
        "theme": layout.get("theme"),
        "rooms": rooms,
        "connections": connections,
        "things": things,
    }


def _card(layout: dict) -> dict:
    metrics = layered_metrics(layout)
    checks = {
        name: {
            "pass": bool(item["pass"]),
            "detail": item.get("detail") or "",
            "blurb": CHECK_BLURB.get(name, ""),
        }
        for name, item in metrics["trajectory"]["checks"].items()
    }
    return {
        "playable": bool(metrics["playable"]["ok"]),
        "trajectory": metrics["trajectory"]["score"],
        "design": metrics["design"]["score"],
        "headline": metrics["headline"],
        "n_pass": metrics["trajectory"]["n_pass"],
        "n_checks": metrics["trajectory"]["n_checks"],
        "checks": checks,
        "check_order": list(CHECK_ORDER),
    }


def _holdout() -> dict | None:
    path = ROOT / "data" / "train" / "graph" / "holdout_report.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        "n": raw.get("n", 0),
        "parsed": raw.get("parsed", 0),
        "playable": raw.get("playable", 0),
        "verified_finishable": raw.get("verified_finishable", 0),
        "playable_rate": raw.get("playable_rate"),
        "verified_finishable_rate": raw.get("verified_finishable_rate"),
        "rows": raw.get("rows") or [],
    }


def _publish_wad(layout_id: str, layout: dict) -> str | None:
    """Write a PWAD under web/maps/ so the browser player can load it."""
    WEB_MAPS.mkdir(parents=True, exist_ok=True)
    dest = WEB_MAPS / f"{layout_id}.wad"
    try:
        build_map(layout, dest)
    except (ValueError, OSError) as exc:
        print(f"wad skip {layout_id}: {exc}", flush=True)
        return None
    return f"maps/{layout_id}.wad"


def main() -> int:
    maps = []
    for path in sorted(LAYOUTS.glob("*.json")):
        layout = json.loads(path.read_text(encoding="utf-8"))
        compact = _compact_layout(layout)
        wad = _publish_wad(path.stem, layout)
        maps.append(
            {
                "id": path.stem,
                "file": path.name,
                "wad": wad,
                "layout": compact,
                "graph": layout_to_graph(layout),
                "grader": _card(layout),
            }
        )
    payload = {
        "project": {
            "name": "Doom Level Agent",
            "course": "EN.601.762 · Johns Hopkins",
            "tagline": "Brief to verified PWAD: graph student, packer, Python grader, UZDoom.",
            "pipeline": [
                {"id": "brief", "title": "Brief", "body": "Natural-language design brief. No coordinates from the author."},
                {"id": "graph", "title": "Graph", "body": "Qwen3-0.6B emits rooms, links, and things. The packer places them on a grid."},
                {"id": "pack", "title": "Pack", "body": "Locks route through the hub. Tall floors become lifts. Start, shotgun, and exit are filled if missing."},
                {"id": "grade", "title": "Grade", "body": "Hull gate plus seven trajectory checks. Design uses six structural bands. Headline mixes trajectory and design."},
                {"id": "build", "title": "Build", "body": "Stage 3 writes UDMF TEXTMAP into a PWAD. The hull gate can refuse the WAD."},
                {"id": "play", "title": "Play", "body": "UZDoom loads Doom2.wad plus the PWAD. The demo card shows grader numbers before the engine starts."},
            ],
        },
        "stats": {
            "layouts": len(maps),
            "train_briefs": len(TRAIN),
            "holdout_briefs": len(HOLDOUT),
            "holdout": _holdout(),
        },
        "briefs": {
            "train": [{"id": bid, "text": text} for bid, text in TRAIN],
            "holdout": [{"id": bid, "text": text} for bid, text in HOLDOUT],
        },
        "maps": maps,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {OUT} maps={len(maps)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
