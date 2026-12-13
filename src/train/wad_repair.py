"""Deterministic layout repairs from grounded WAD critic feedback."""

from __future__ import annotations

import copy
from typing import Any

from pipeline.stage2_layout import SYSTEM
from train.sft import REPAIR_TASK, ChatRecord, dumps_json

MONSTERS = {"Zombieman", "ShotgunGuy", "Imp", "Demon"}
WALLS = [
    "STARTAN3",
    "BROWN96",
    "SLADWALL",
    "GSTONE1",
    "COMPSPAN",
    "STONE2",
    "METAL2",
    "PIPEWAL1",
]
FLATS = ["FLOOR0_1", "FLOOR1_1", "NUKAGE1", "FLAT5_4", "GRASS1", "MFLR8_1"]


def _rooms_overlap(a: dict[str, Any], b: dict[str, Any], gap: int = 48) -> bool:
    return not (
        a["x"] + a["w"] + gap <= b["x"]
        or b["x"] + b["w"] + gap <= a["x"]
        or a["y"] + a["h"] + gap <= b["y"]
        or b["y"] + b["h"] + gap <= a["y"]
    )


def _add_combat(layout: dict[str, Any]) -> None:
    rooms = layout.get("rooms") or []
    if not rooms:
        return
    arena = next(
        (r for r in rooms if r.get("role") == "arena" or "arena" in str(r.get("id") or "")),
        rooms[-1],
    )
    things = layout.setdefault("things", [])
    n_mon = sum(1 for t in things if t.get("type") in MONSTERS)
    need = max(0, 10 - n_mon)
    cx = int(arena["x"] + arena["w"] / 2)
    cy = int(arena["y"] + arena["h"] / 2)
    types = ["Imp", "Zombieman", "ShotgunGuy", "Demon"]
    for i in range(need):
        things.append(
            {
                "type": types[i % len(types)],
                "x": cx + (i % 3) * 32 - 32,
                "y": cy + (i // 3) * 32 - 32,
                "angle": 90,
            }
        )
    if not any(t.get("type") == "Shotgun" for t in things):
        start = next((r for r in rooms if r.get("role") == "start"), rooms[0])
        things.append(
            {
                "type": "Shotgun",
                "x": int(start["x"]) + 64,
                "y": int(start["y"]) + 64,
                "angle": 0,
            }
        )


def _diversify_textures(layout: dict[str, Any]) -> None:
    for i, room in enumerate(layout.get("rooms") or []):
        room["wall_texture"] = WALLS[i % len(WALLS)]
        room["floor_flat"] = FLATS[i % len(FLATS)]
        room["ceil_flat"] = "CEIL1_1" if i % 2 == 0 else "CEIL1_2"
        room["light"] = 90 + (i * 28) % 130


def _add_optional_wing(layout: dict[str, Any]) -> None:
    rooms = layout.setdefault("rooms", [])
    if not rooms or any(r.get("id") == "critic_wing" for r in rooms):
        return
    hub = next(
        (r for r in rooms if r.get("role") == "hub" or "hub" in str(r.get("id") or "")),
        rooms[0],
    )
    candidates = [
        {"x": int(hub["x"] + hub["w"] + 64), "y": int(hub["y"])},
        {"x": int(hub["x"] - 192 - 64), "y": int(hub["y"])},
        {"x": int(hub["x"]), "y": int(hub["y"] + hub["h"] + 64)},
        {"x": int(hub["x"]), "y": int(hub["y"] - 192 - 64)},
    ]
    wing = {
        "id": "critic_wing",
        "w": 192,
        "h": 192,
        "floor_height": int(hub.get("floor_height") or 0),
        "ceiling_height": 128,
        "floor_flat": "MFLR8_1",
        "ceil_flat": "CEIL1_1",
        "wall_texture": "STONE2",
        "light": 110,
        "role": "optional",
        "shape": "wide",
        "design": "Optional wing added from critic feedback",
    }
    placed = None
    for pos in candidates:
        cand = {**wing, **pos}
        if any(_rooms_overlap(cand, r) for r in rooms):
            continue
        placed = cand
        break
    if placed is None:
        return
    rooms.append(placed)
    layout.setdefault("connections", []).append(
        {
            "a": hub["id"],
            "b": "critic_wing",
            "kind": "door",
            "width": 64,
            "design": "optional wing from critic repair",
        }
    )
    things = layout.setdefault("things", [])
    things.append(
        {
            "type": "HealthBonus",
            "x": int(placed["x"] + 64),
            "y": int(placed["y"] + 64),
            "angle": 0,
        }
    )


def apply_feedback_repairs(
    layout: dict[str, Any],
    feedback: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Apply geometry fixes implied by critic feedback. Hull-gate still runs at build."""
    out = copy.deepcopy(layout)
    blob = " ".join(
        f"{row.get('axis')} {row.get('evidence')} {row.get('fix')}"
        for row in (feedback or [])
    ).lower()
    axes = {str(row.get("axis") or "") for row in (feedback or [])}
    if "fun" in axes or "monster" in blob or "combat" in blob:
        _add_combat(out)
    if "art" in axes or "texture" in blob or "light" in blob:
        _diversify_textures(out)
    if "design" in axes or "wing" in blob or "sector" in blob:
        _add_optional_wing(out)
    if "intrigue" in axes or "secret" in blob:
        _add_optional_wing(out)
    return out


def repair_record(
    name: str,
    layout: dict[str, Any],
    report: dict[str, Any],
    repaired: dict[str, Any],
) -> ChatRecord:
    feedback = report.get("feedback") or []
    user = (
        f"Playtest critic for {name}: headline {report.get('headline')}/5 "
        f"verdict={report.get('verdict')} completeness={((report.get('completeness') or {}).get('label'))}.\n"
        "Fix each item. Return the full corrected DoomLayoutV0 JSON.\n"
        + dumps_json(
            [
                {
                    "axis": r.get("axis"),
                    "severity": r.get("severity"),
                    "evidence": r.get("evidence"),
                    "fix": r.get("fix"),
                }
                for r in feedback
            ]
        )
        + "\nOriginal layout name: "
        + str(layout.get("name") or name)
    )
    return ChatRecord(
        id=f"verified:{name}:repair:wad_critic",
        source="verified",
        task=REPAIR_TASK,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
            {"role": "assistant", "content": dumps_json(repaired)},
        ],
        meta={
            "layout": name,
            "fix": "wad_critic_feedback",
            "headline_before": report.get("headline"),
        },
    )


def rescore_repairs(
    root,
    names: tuple[str, ...] = ("proto_techbase_v1", "brine_pump_station"),
) -> list[dict[str, Any]]:
    """Rebuild repaired layouts and re-score them. Pass line stays 3.5."""
    import json
    import tempfile
    from pathlib import Path

    from critic.wad_eval import evaluate_wad
    from pipeline.stage3_build import build_map

    root = Path(root)
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for name in names:
            layout_path = root / "data" / "layouts" / f"{name}.json"
            wad = root / "data" / "maps" / f"{name}.wad"
            layout = json.loads(layout_path.read_text(encoding="utf-8"))
            before = evaluate_wad(wad, use_ollama=False)
            repaired = apply_feedback_repairs(layout, before.get("feedback"))
            out = tmp_path / f"{name}_repaired.wad"
            build_map(repaired, out)
            after = evaluate_wad(out, use_ollama=False)
            rows.append(
                {
                    "name": name,
                    "before": before.get("headline"),
                    "after": after.get("headline"),
                    "before_verdict": before.get("verdict"),
                    "after_verdict": after.get("verdict"),
                    "under_pass": (after.get("headline") or 9) < 3.5,
                    "rose": (after.get("headline") or 0) >= (before.get("headline") or 0),
                }
            )
    return rows
