#!/usr/bin/env python3
"""Sample a batch of hull-playable maps from distinct briefs.

Loads the graph student once. Keeps the first playable sample whose room
roles, locks, and monsters differ from maps already accepted in this run.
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

from build_showcase import _card, _compact_layout  # noqa: E402
from demo_level import _fix_layout  # noqa: E402
from generate_level import realize  # noqa: E402
from pipeline.hull_gate import assert_hull_ok  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402
from train.fit_lora import generate_layout, load_generator  # noqa: E402
from train.graph import layout_to_graph  # noqa: E402

MONSTERS = {"Zombieman", "ShotgunGuy", "Imp"}
ATTEMPTS = 5
BRIEFS = (
    ("quay", "Quay pumphouse at night: bright locker start with a shotgun, narrow choke, hub, yellow key in a side room, yellow-locked arena with one zombieman, quiet exit switch."),
    ("core", "Reactor core tour: safe start, shotgun before any fight, hub, red key in a side room, red-locked core with two imps, lift up into a calm exit."),
    ("silo", "Converted silo: ground-floor start with a shotgun, lift up to a hub, blue key still on the ground floor, blue-locked upper room, exit switch."),
    ("pier", "Pier house: bright start, dark choke, hub with a pillar, yellow key alcove, yellow-locked fight with one imp, exit bay."),
    ("vault", "Vault antechamber: start with a shotgun and no monsters, hub, yellow key, yellow door, exit switch in the room beyond the lock."),
    ("kiln", "Kiln: low start with a shotgun, lift to the hub, red key on the low floor, red-locked kiln with one shotgun guy, exit switch."),
    ("drain", "Drain gallery: start, one door, hub, blue key wing, blue-locked arena with one zombieman, step-free exit switch room."),
    ("annex", "North annex: start with a shotgun, hub, blue key, blue-locked room with two imps, exit switch. No choke corridor."),
    ("gantry", "Gantry walk: start on a catwalk with a shotgun, hub, yellow key nook, yellow-locked machine hall with one imp, quiet exit."),
    ("intake", "Intake tower: bright start, dark shaft choke, hub, blue key, blue-locked fan room, lift to the exit."),
    ("cistern", "Underground cistern: bright start, dark choke, hub, yellow key pocket, yellow-locked arena, raised exit bay."),
    ("foundry", "Slag foundry: open start with a shotgun, hub, red key alcove, red-locked arena with two imps, exit switch."),
)


def _signature(layout: dict) -> tuple:
    roles = tuple(room.get("role") for room in layout.get("rooms") or [])
    locks = tuple(sorted((conn.get("lock") or "") for conn in layout.get("connections") or []))
    monsters = tuple(sorted(thing["type"] for thing in layout.get("things") or [] if thing.get("type") in MONSTERS))
    floors = tuple(int(room.get("floor_height") or 0) for room in layout.get("rooms") or [])
    return roles, locks, monsters, floors


def _sample(slug: str, brief: str, tok, model, seen: set[tuple]) -> dict | None:
    gen = ROOT / "data" / "train" / "graph" / "generator"
    fallback = None
    for attempt in range(1, ATTEMPTS + 1):
        print(f"  sample {attempt}/{ATTEMPTS}", flush=True)
        obj = generate_layout(gen, brief, sample=True, tok=tok, model=model)
        if not obj:
            print("  unparsed", flush=True)
            continue
        try:
            graph, layout = realize(obj, slug)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"  realize fail: {exc}", flush=True)
            continue
        graph, layout, grade, repairs = _fix_layout(graph, layout, brief=brief, local_only=True)
        if not grade["playable_ok"]:
            failed = ",".join(grade["failed_checks"]) or "hull"
            print(f"  flawed ({failed})", flush=True)
            continue
        layout["name"] = f"brief_{slug}"
        layout["brief"] = brief
        try:
            assert_hull_ok(layout)
        except ValueError as exc:
            print(f"  hull: {exc}", flush=True)
            continue
        sig = _signature(layout)
        row = {
            "id": f"brief_{slug}",
            "brief": brief,
            "attempt": attempt,
            "headline": grade["headline"],
            "playable_ok": True,
            "generator_ok": grade["generator_ok"],
            "checks": f"{grade['n_pass']}/{grade['n_checks']}",
            "signature": {
                "roles": list(sig[0]),
                "locks": [lock for lock in sig[1] if lock],
                "monsters": list(sig[2]),
            },
            "layout": layout,
            "distinct": sig not in seen,
        }
        print(
            f"  playable headline={grade['headline']:.3f} checks={row['checks']} distinct={row['distinct']}",
            flush=True,
        )
        if row["distinct"]:
            seen.add(sig)
            return row
        fallback = row
    if fallback:
        seen.add(_signature(fallback["layout"]))
        fallback["distinct"] = False
        return fallback
    return None


def _publish_showcase(rows: list[dict]) -> None:
    path = ROOT / "web" / "data" / "showcase.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    fresh = [row["id"] for row in rows]
    maps = [item for item in payload.get("maps") or [] if item.get("id") not in fresh and not str(item.get("id", "")).startswith("brief_")]
    for row in rows:
        layout = row["layout"]
        maps.append(
            {
                "id": row["id"],
                "file": f"{row['id']}.json",
                "wad": f"maps/{row['id']}.wad",
                "layout": _compact_layout(layout),
                "graph": layout_to_graph(layout),
                "grader": _card(layout),
            }
        )
    payload["maps"] = maps
    if isinstance(payload.get("stats"), dict):
        payload["stats"]["layouts"] = len(maps)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"showcase maps={len(maps)}", flush=True)


def main() -> int:
    gen = ROOT / "data" / "train" / "graph" / "generator"
    if not (gen / "adapter_config.json").exists():
        print(f"Missing generator: {gen}", file=sys.stderr)
        return 2
    tok, model = load_generator(gen)
    rows = []
    seen: set[tuple] = set()
    try:
        for slug, brief in BRIEFS:
            print(f"=== {slug} ===", flush=True)
            row = _sample(slug, brief, tok, model, seen)
            if row is None:
                print(f"{slug}: no playable sample", flush=True)
                continue
            layout = row["layout"]
            out_json = ROOT / "data" / "layouts" / f"{row['id']}.json"
            out_wad = ROOT / "data" / "maps" / f"{row['id']}.wad"
            web_wad = ROOT / "web" / "maps" / f"{row['id']}.wad"
            out_json.write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
            build_map(layout, out_wad)
            build_map(layout, web_wad)
            saved = {key: value for key, value in row.items() if key != "layout"}
            rows.append(saved)
            print(json.dumps(saved), flush=True)
    finally:
        del tok, model
    if len(rows) < 8:
        print(f"only {len(rows)} playable maps", file=sys.stderr)
        return 1
    report = ROOT / "data" / "maps" / "prompt_set.json"
    report.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    _publish_showcase([{**row, "layout": json.loads((ROOT / "data" / "layouts" / f"{row['id']}.json").read_text(encoding="utf-8"))} for row in rows])
    print(f"wrote {len(rows)} maps", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
