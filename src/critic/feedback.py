"""Geometry-grounded critic feedback. Neighbor lessons are not the diagnosis."""

from __future__ import annotations

from typing import Any

from critic.taste import TASTE, _title_sim, overall_taste, wad_completeness

# Stage 2 / repair prompts: layout rules, not pasted analog critic lines.
LAYOUT_LESSONS = [
    "A key plus an exit is not a level — add a second wing off the hub.",
    "Place a combat peak after the first weapon, then a rest before the exit.",
    "Give each zone a wall family and one landmark texture so the player knows where they are.",
    "One locked door and a reachable exit must sit on a walkable path.",
    "If the map is larger than a hub, hint one optional wing that is not required.",
    "Contrast a bright landmark against darker service space.",
    "Break the orthogonal box: punch real two-sided openings, not a rectangle of one-sided walls.",
    "Full finished maps need size, a monster peak, texture variety, and a real path — not just a keycard.",
]

_SEV_RANK = {"major": 0, "moderate": 1, "polish": 2}


def feedback_from_features(
    feats: dict[str, Any],
    completeness: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return {axis, severity, evidence, fix} rows that cite this WAD's geometry."""
    full = completeness if completeness is not None else wad_completeness(feats)
    n_sec = int(feats.get("n_sectors") or 0)
    n_mon = int(feats.get("n_monsters") or 0)
    n_wep = int(feats.get("n_weapons") or 0)
    n_keys = int(feats.get("n_keys") or 0)
    n_sec_secret = int(feats.get("n_secrets") or 0)
    walls = int(feats.get("n_unique_walls") or 0)
    flats = int(feats.get("n_unique_flats") or 0)
    light_span = float(feats.get("light_span") or 0)
    path_len = int(feats.get("path_length") or 0)
    reached = float(feats.get("reached_exit") or 0)
    two = float(feats.get("two_sided_frac") or 0)
    label = str(full.get("label") or "")
    items: list[dict[str, Any]] = []

    def add(axis: str, severity: str, evidence: str, fix: str) -> None:
        items.append(
            {
                "axis": axis,
                "severity": severity,
                "evidence": evidence,
                "fix": fix,
            }
        )

    if n_sec <= 6:
        add(
            "design",
            "major",
            f"{n_sec} sectors ({label or 'stub'})",
            "A key plus an exit is not a level — add a second wing off the hub.",
        )
    elif n_sec <= 12:
        add(
            "design",
            "major",
            f"{n_sec} sectors ({label or 'straightforward'})",
            "Grow the hub: a second wing and a real mid-map, not a key-and-exit loop.",
        )
    elif n_sec < 40 and label in {"straightforward", "stub"}:
        add(
            "design",
            "moderate",
            f"{n_sec} sectors, completeness {full.get('score')}",
            "Add rooms until the map reads as a place, not a corridor with a lock.",
        )

    if n_mon < 8:
        add(
            "fun",
            "major",
            f"{n_mon} monsters in {n_sec} sectors",
            "Place a combat peak of 8–12 after the first weapon, then a rest.",
        )
    elif n_mon < 20 and n_sec >= 16:
        add(
            "fun",
            "moderate",
            f"{n_mon} monsters in {n_sec} sectors — combat never peaks",
            "Double the mid-map fight and give the shotgun before it.",
        )
    if n_wep < 1 and n_sec >= 8:
        add(
            "fun",
            "moderate",
            "no placed weapons",
            "Give the shotgun before the first real fight.",
        )

    if walls <= 3:
        add(
            "art",
            "major",
            f"{walls} wall textures / {flats} flats",
            "Give each zone a wall family and one landmark texture.",
        )
    elif walls < 8:
        add(
            "art",
            "moderate",
            f"{walls} wall textures / {flats} flats",
            "Split the map into two texture families so wings read as different places.",
        )
    if light_span < 40 and n_sec >= 8:
        add(
            "art",
            "moderate",
            f"light span {light_span:.0f}",
            "Contrast a bright landmark against darker service space.",
        )

    if path_len == 0 and n_sec >= 8:
        add(
            "design",
            "major",
            f"path_length 0, reached_exit={bool(reached)}",
            "One locked door and a reachable exit must sit on a walkable path.",
        )
    if n_sec_secret == 0 and n_sec >= 20:
        add(
            "intrigue",
            "moderate",
            f"{n_sec} sectors, 0 secrets, {n_keys} keys",
            "Hint one optional wing that is not required to finish.",
        )
    if two < 0.22 and n_sec >= 15:
        add(
            "design",
            "moderate",
            f"two-sided fraction {two:.2f}",
            "Break the orthogonal box: punch real two-sided openings.",
        )

    if label in {"full", "complete"} and not items:
        add(
            "design",
            "polish",
            f"{n_sec} sectors, {n_mon} monsters, {walls} walls, path {path_len} ({label})",
            "Keep the combat peak, landmark per zone, and a readable path — polish, not a stub rewrite.",
        )
    elif label in {"full", "complete"}:
        add(
            "design",
            "polish",
            f"completeness {full.get('score')} ({label}): {n_sec} sectors, {n_mon} monsters",
            "This already reads as a full level; only polish pacing and landmarks.",
        )

    items.sort(key=lambda r: (_SEV_RANK.get(r["severity"], 9), TASTE.index(r["axis"]) if r["axis"] in TASTE else 9))
    return items[:8]


def cite_failed_full_map(
    feedback: list[dict[str, Any]],
    *,
    taste: dict[str, Any] | None,
    neighbors: list[tuple[float, dict[str, Any]]] | None,
    completeness: dict[str, Any] | None,
    query_title: str | None,
) -> list[dict[str, Any]]:
    """A finished map that misses pass cites the title-matched comment, not polish."""
    label = str((completeness or {}).get("label") or "")
    overall = overall_taste(taste) if taste else None
    if label not in {"full", "complete"} or overall is None or overall >= 3.5:
        return feedback
    matched = None
    for _sim, card in neighbors or []:
        if query_title and _title_sim(query_title, card) >= 0.7:
            matched = card
            break
    if matched is None:
        return feedback
    fun = (taste.get("fun") or {}).get("score") if taste else None
    title = str(matched.get("title") or query_title)
    excerpt = " ".join(str(matched.get("excerpt") or "").split())
    evidence = f"{title}: fun {fun}"
    if excerpt:
        evidence = f"{evidence}. {excerpt}"
    row = {
        "axis": "fun",
        "severity": "major",
        "evidence": evidence[:180],
        "fix": (
            "Players rejected this finished map. Fix the opening fight and "
            "the pacing the comment names before any polish."
        ),
    }
    kept = []
    for item in feedback:
        fix = str(item.get("fix") or "").lower()
        if "only polish" in fix or "already reads as a full level" in fix:
            continue
        kept.append(item)
    return [row, *kept][:8]


def lessons_from_feedback(feedback: list[dict[str, Any]], *, k: int = 8) -> list[str]:
    out: list[str] = []
    for row in feedback:
        fix = str(row.get("fix") or "").strip()
        if fix and fix not in out:
            out.append(fix)
        if len(out) >= k:
            break
    return out


def grounded_layout_lessons() -> list[str]:
    return list(LAYOUT_LESSONS)
