"""Geometry features from a classic or UDMF WAD (no layout JSON required)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from wad.classic import (
    EXIT_SPECIALS,
    KEY_TYPES,
    LOCKED_SPECIALS,
    ML_TWOSIDED,
    PLAYER1_START,
    ClassicMap,
    load_classic_map,
)
from wad.io import list_map_names, read_textmap, wad_kind

WEAPON_TYPES = {2001, 2002, 2003, 2004, 2005, 2006, 82}
MONSTER_TYPES = {
    3004, 9, 3001, 3002, 3006, 3005, 16, 7, 84, 3003, 58,
    64, 65, 66, 67, 68, 69, 71,
}
# UDMF / ZDoom exit
UDMF_EXIT_SPECIALS = {11, 51, 52, 124, 197, 198, 243}
SECRET_SPECIAL = 9

# Filename stem → comment-bank title so title-match beats analog kNN.
TITLE_HINTS = {
    "trouble": "Trouble on Titan",
    "simple": "simple",
    "dickie02": "dickie02",
    "hero": "hero",
    "project1": "Project1",
    "william": "William",
}

FEATURE_KEYS = [
    "n_sectors",
    "n_linedefs",
    "n_things",
    "n_vertices",
    "n_monsters",
    "n_weapons",
    "n_keys",
    "n_exits",
    "n_secrets",
    "n_unique_walls",
    "n_unique_flats",
    "light_min",
    "light_max",
    "light_span",
    "height_span",
    "two_sided_frac",
    "path_length",
    "coverage",
    "reached_exit",
    "n_locks_path",
    "avg_branching",
    "player_starts",
]


def _block_fields(body: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for fm in re.finditer(r"(\w+)\s*=\s*([^;]+);", body):
        k, v = fm.group(1), fm.group(2).strip()
        if v in ("true", "false"):
            fields[k] = v == "true"
        elif v.startswith('"'):
            fields[k] = v.strip('"')
        else:
            try:
                fields[k] = int(float(v)) if "." in v else int(v)
            except ValueError:
                fields[k] = v
    return fields


def parse_udmf_all(text: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {
        "vertex": [],
        "linedef": [],
        "sidedef": [],
        "sector": [],
        "thing": [],
    }
    for m in re.finditer(
        r"(vertex|linedef|sidedef|sector|thing)\s*(?://[^\n]*)?\s*\{([^}]*)\}",
        text,
    ):
        out[m.group(1)].append(_block_fields(m.group(2)))
    return out


def _std(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    mean = sum(vals) / len(vals)
    var = sum((x - mean) ** 2 for x in vals) / len(vals)
    return math.sqrt(var)


def features_from_classic(m: ClassicMap, path_report: dict[str, Any] | None = None) -> dict[str, Any]:
    walls = []
    for sd in m.sidedefs:
        for tex in (sd.tex_upper, sd.tex_lower, sd.tex_middle):
            if tex and tex not in {"-", ""}:
                walls.append(tex)
    flats = []
    lights = []
    heights = []
    for s in m.sectors:
        if s.floor_pic:
            flats.append(s.floor_pic)
        if s.ceil_pic:
            flats.append(s.ceil_pic)
        lights.append(float(s.light))
        heights.append(float(s.ceiling_height - s.floor_height))
    two = sum(1 for ld in m.linedefs if ld.flags & ML_TWOSIDED)
    n_ld = max(len(m.linedefs), 1)
    pr = path_report or {}
    feats = {
        "format": "classic",
        "map": m.name,
        "n_sectors": len(m.sectors),
        "n_linedefs": len(m.linedefs),
        "n_things": len(m.things),
        "n_vertices": len(m.vertices),
        "n_monsters": sum(1 for t in m.things if t.type in MONSTER_TYPES),
        "n_weapons": sum(1 for t in m.things if t.type in WEAPON_TYPES),
        "n_keys": sum(1 for t in m.things if t.type in KEY_TYPES),
        "n_exits": sum(1 for ld in m.linedefs if ld.special in EXIT_SPECIALS),
        "n_secrets": sum(1 for ld in m.linedefs if ld.special == SECRET_SPECIAL),
        "n_unique_walls": len(set(walls)),
        "n_unique_flats": len(set(flats)),
        "light_min": min(lights) if lights else 0,
        "light_max": max(lights) if lights else 0,
        "light_span": (max(lights) - min(lights)) if lights else 0,
        "height_span": (max(heights) - min(heights)) if heights else 0,
        "two_sided_frac": round(two / n_ld, 3),
        "path_length": int(pr.get("path_length") or 0),
        "coverage": float(pr.get("coverage") or 0),
        "reached_exit": 1.0 if pr.get("reached_exit") else 0.0,
        "n_locks_path": len(pr.get("locks_used") or []),
        "avg_branching": float(pr.get("avg_branching_on_path") or 0),
        "player_starts": sum(1 for t in m.things if t.type == PLAYER1_START),
        "n_locked_specials": sum(1 for ld in m.linedefs if ld.special in LOCKED_SPECIALS),
        "light_std": round(_std(lights), 2),
    }
    feats["tags"] = _tags_from_feats(feats)
    feats["blob"] = _blob_from_feats(feats)
    return feats


def features_from_udmf(text: str, map_name: str = "MAP01") -> dict[str, Any]:
    blocks = parse_udmf_all(text)
    walls: list[str] = []
    for sd in blocks["sidedef"]:
        for k in ("texturetop", "texturebottom", "texturemiddle"):
            v = sd.get(k)
            if v and v not in {"-", ""}:
                walls.append(str(v))
    flats: list[str] = []
    lights: list[float] = []
    heights: list[float] = []
    for s in blocks["sector"]:
        if s.get("texturefloor"):
            flats.append(str(s["texturefloor"]))
        if s.get("textureceiling"):
            flats.append(str(s["textureceiling"]))
        if "lightlevel" in s:
            lights.append(float(s["lightlevel"]))
        elif "light" in s:
            lights.append(float(s["light"]))
        fh = float(s.get("heightfloor") or 0)
        ch = float(s.get("heightceiling") or 128)
        heights.append(ch - fh)
    two = sum(1 for ld in blocks["linedef"] if ld.get("twosided") or "sideback" in ld)
    n_ld = max(len(blocks["linedef"]), 1)
    things = blocks["thing"]
    types = [int(t.get("type") or 0) for t in things]
    n_exits = sum(
        1
        for ld in blocks["linedef"]
        if int(ld.get("special") or 0) in UDMF_EXIT_SPECIALS
    )
    feats = {
        "format": "udmf",
        "map": map_name,
        "n_sectors": len(blocks["sector"]),
        "n_linedefs": len(blocks["linedef"]),
        "n_things": len(things),
        "n_vertices": len(blocks["vertex"]),
        "n_monsters": sum(1 for t in types if t in MONSTER_TYPES),
        "n_weapons": sum(1 for t in types if t in WEAPON_TYPES),
        "n_keys": sum(1 for t in types if t in KEY_TYPES),
        "n_exits": n_exits,
        "n_secrets": sum(
            1
            for ld in blocks["linedef"]
            if ld.get("secret") or int(ld.get("special") or 0) == SECRET_SPECIAL
        ),
        "n_unique_walls": len(set(walls)),
        "n_unique_flats": len(set(flats)),
        "light_min": min(lights) if lights else 0,
        "light_max": max(lights) if lights else 0,
        "light_span": (max(lights) - min(lights)) if lights else 0,
        "height_span": (max(heights) - min(heights)) if heights else 0,
        "two_sided_frac": round(two / n_ld, 3),
        "path_length": 0,
        "coverage": 0.0,
        "reached_exit": 1.0 if n_exits else 0.0,
        "n_locks_path": 0,
        "avg_branching": 0.0,
        "player_starts": sum(1 for t in types if t == PLAYER1_START),
        "n_locked_specials": sum(
            1 for ld in blocks["linedef"] if int(ld.get("locknumber") or 0) > 0
        ),
        "light_std": round(_std(lights), 2),
    }
    feats["tags"] = _tags_from_feats(feats)
    feats["blob"] = _blob_from_feats(feats)
    return feats


def _tags_from_feats(f: dict[str, Any]) -> list[str]:
    tags = []
    if f.get("n_keys"):
        tags += ["key", "lock"]
    if f.get("n_secrets"):
        tags.append("secret")
    if f.get("n_exits"):
        tags.append("exit")
    if f.get("reached_exit"):
        tags.append("finishable")
    if (f.get("n_sectors") or 0) >= 20:
        tags.append("complex")
    if (f.get("n_unique_walls") or 0) >= 8:
        tags.append("theming")
    if (f.get("light_span") or 0) >= 80:
        tags.append("light-hierarchy")
    if (f.get("n_monsters") or 0) >= 8:
        tags.append("combat")
    if (f.get("n_monsters") or 0) >= 24:
        tags.append("slaughter")
    if (f.get("n_weapons") or 0) >= 1:
        tags.append("weapon")
    if (f.get("height_span") or 0) >= 48:
        tags.append("height")
    if (f.get("avg_branching") or 0) >= 2:
        tags.append("hub")
    if (f.get("n_sectors") or 0) <= 6:
        tags.append("compact")
    if (f.get("n_sectors") or 0) >= 40 and (f.get("n_monsters") or 0) >= 20:
        tags += ["full", "complete"]
    elif (f.get("n_sectors") or 0) <= 12:
        tags.append("straightforward")
    return tags


def _blob_from_feats(f: dict[str, Any]) -> str:
    return " ".join(
        [
            str(f.get("map") or ""),
            str(f.get("format") or ""),
            " ".join(f.get("tags") or []),
            f"sectors {f.get('n_sectors')}",
            "key" if f.get("n_keys") else "",
            "combat" if (f.get("n_monsters") or 0) > 4 else "",
        ]
    ).lower()


def extract_wad_features(
    path: Path | str,
    *,
    map_name: str | None = None,
) -> dict[str, Any]:
    path = Path(path)
    kind = wad_kind(path)
    names = list_map_names(path)
    chosen = map_name or (names[0] if names else None)
    path_report = None
    if kind == "classic":
        try:
            from path.critical_path import extract_critical_path_from_wad

            path_report = extract_critical_path_from_wad(path, map_name=chosen)
        except Exception as exc:  # noqa: BLE001
            path_report = {"ok": False, "error": str(exc)}
        m = load_classic_map(path, map_name=chosen)
        feats = features_from_classic(m, path_report if path_report.get("ok") else None)
        feats["path_ok"] = bool(path_report and path_report.get("ok"))
        feats["path_error"] = None if feats["path_ok"] else (path_report or {}).get("error")
        if path_report and path_report.get("ok"):
            feats["path_length"] = int(path_report.get("path_length") or 0)
            feats["coverage"] = float(path_report.get("coverage") or 0)
            feats["reached_exit"] = 1.0 if path_report.get("reached_exit") else 0.0
            feats["n_locks_path"] = len(path_report.get("locks_used") or [])
            feats["avg_branching"] = float(path_report.get("avg_branching_on_path") or 0)
            feats["tags"] = _tags_from_feats(feats)
            feats["blob"] = _blob_from_feats(feats)
        feats["path_report"] = {
            k: path_report.get(k)
            for k in (
                "ok",
                "reached_exit",
                "path_length",
                "coverage",
                "keys_collected",
                "error",
            )
            if path_report
        }
    else:
        text = read_textmap(path, map_name=chosen)
        feats = features_from_udmf(text, map_name=chosen or "MAP01")
        feats["path_ok"] = False
        feats["path_error"] = "udmf-no-classic-path"
        feats["path_report"] = {"ok": False, "source": "udmf"}
    feats["wad"] = str(path)
    feats["kind"] = kind
    feats["maps"] = names
    feats["title"] = TITLE_HINTS.get(path.stem.lower(), path.stem)
    return feats


def refresh_derived(feats: dict[str, Any]) -> dict[str, Any]:
    """Recompute tags/blob after mutating geometry counts (synthetic clones)."""
    feats["tags"] = _tags_from_feats(feats)
    feats["blob"] = _blob_from_feats(feats)
    return feats


def feature_vector(feats: dict[str, Any]) -> list[float]:
    return [float(feats.get(k) or 0.0) for k in FEATURE_KEYS]
