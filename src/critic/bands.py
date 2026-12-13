"""Structural design score as fixed bands.

Six non-vision criteria, each 0, 1, or 2, from the evidence the rubric
heuristics already compute. The room-count multiplier and the vision proxies
stay out of this number. The published score maps the band total onto 0–5.
"""

from __future__ import annotations

from typing import Any

from critic.scorer import (
    score_breadcrumbs,
    score_choke_points_and_arenas,
    score_escalation,
    score_intensity_curve,
    score_introduction,
    score_symmetry,
)

BAND_CRITERIA = (
    "breadcrumbs",
    "intensity_curve",
    "choke_points_and_arenas",
    "symmetry_vs_asymmetry",
    "introduction",
    "escalation",
)


def _band_breadcrumbs(layout: dict[str, Any]) -> int:
    evidence = score_breadcrumbs(layout).evidence
    pickups = int(evidence.get("pickups") or 0)
    spread = int(evidence.get("rooms_with_pickups") or 0)
    mid = int(evidence.get("mid_hits") or 0)
    if pickups <= 0:
        return 0
    if spread >= 2 and mid > 0:
        return 2
    return 1


def _band_intensity(layout: dict[str, Any]) -> int:
    evidence = score_intensity_curve(layout).evidence
    densities = evidence.get("densities") or []
    if not densities:
        return 0
    start_m = int(evidence.get("start_monsters") or 0)
    peak = evidence.get("peak_index")
    if start_m == 0 and peak is not None and int(peak) >= max(1, len(densities) // 2):
        return 2
    return 1


def _band_choke(layout: dict[str, Any]) -> int:
    evidence = score_choke_points_and_arenas(layout).evidence
    chokes = int(evidence.get("chokes") or 0)
    props = int(evidence.get("props") or 0)
    closets = int(evidence.get("closets") or 0)
    if chokes <= 0 and props <= 0 and closets <= 0:
        return 0
    if chokes > 0 and (props > 0 or closets > 0):
        return 2
    return 1


def _band_symmetry(layout: dict[str, Any]) -> int:
    evidence = score_symmetry(layout).evidence
    unique = int(evidence.get("unique_footprints") or 0)
    if len(layout.get("rooms") or []) < 2 or unique <= 1:
        return 0
    if unique >= 3:
        return 2
    return 1


def _band_introduction(layout: dict[str, Any]) -> int:
    evidence = score_introduction(layout).evidence
    weapons = int(evidence.get("weapons") or 0)
    doors = int(evidence.get("doors") or 0)
    keys = int(evidence.get("keys") or 0)
    start_m = int(evidence.get("start_monsters") or 0)
    if weapons <= 0:
        return 0
    if start_m <= 1 and (doors > 0 or keys > 0):
        return 2
    return 1


def _band_escalation(layout: dict[str, Any]) -> int:
    evidence = score_escalation(layout).evidence
    counts = list(evidence.get("monster_counts_by_traversal") or [])
    if not counts or sum(counts) <= 0:
        return 0
    kinds = int(evidence.get("monster_types") or 0)
    if max(counts) > min(counts) and (kinds >= 2 or counts[-1] >= counts[0]):
        return 2
    return 1


_FNS = {
    "breadcrumbs": _band_breadcrumbs,
    "intensity_curve": _band_intensity,
    "choke_points_and_arenas": _band_choke,
    "symmetry_vs_asymmetry": _band_symmetry,
    "introduction": _band_introduction,
    "escalation": _band_escalation,
}


def design_bands(layout: dict[str, Any]) -> dict[str, Any]:
    bands = {name: _FNS[name](layout) for name in BAND_CRITERIA}
    total = sum(bands.values())
    maximum = 2 * len(BAND_CRITERIA)
    score = round(5.0 * total / maximum, 3) if maximum else 0.0
    return {"score": score, "bands": bands, "band_max": 2, "calibration": "bands-v1"}
