"""Community critic: gold Cacoward/Wadazine cards + optional Ollama."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from train.comments import CRITIC_SYSTEM, tag_pillars

ROOT = Path(__file__).resolve().parents[2]
GOLD_PATH = ROOT / "data" / "train" / "eval" / "gold_reviews.json"
DEFAULT_API = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("CRITIC_MODEL") or os.environ.get("LAYOUT_MODEL", "qwen3-coder:30b")

PILLARS = ("navigation", "pacing", "mechanics", "affordances", "narrative")
CAT_TO_PILLAR = {
    "navigation_and_orientation": "navigation",
    "pacing_and_flow": "pacing",
    "mechanic_utilization": "mechanics",
    "affordance_and_signifiers": "affordances",
    "narrative_integration": "narrative",
}


def load_gold(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or GOLD_PATH
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return list(data.get("reviews") or [])


def summarize_layout(layout: dict[str, Any]) -> dict[str, Any]:
    rooms = layout.get("rooms") or []
    conns = layout.get("connections") or []
    things = layout.get("things") or []
    props = layout.get("props") or []
    textures = {r.get("wall_texture") for r in rooms if r.get("wall_texture")}
    lights = [int(r["light"]) for r in rooms if r.get("light") is not None]
    locks = sorted({c["lock"] for c in conns if c.get("lock")})
    roles = [r.get("role") or r.get("id") for r in rooms]
    return {
        "name": layout.get("name"),
        "theme": layout.get("theme"),
        "brief": (layout.get("brief") or "")[:400],
        "n_rooms": len(rooms),
        "n_connections": len(conns),
        "locks": locks,
        "has_hub": any("hub" in str(x).lower() for x in roles),
        "has_lift": any(c.get("kind") == "lift" for c in conns),
        "has_closet": bool(layout.get("closets")),
        "has_l_room": any(r.get("shape") == "L" for r in rooms),
        "n_monsters": sum(
            1
            for t in things
            if t.get("type") in {"Zombieman", "ShotgunGuy", "Imp", "Demon"}
        ),
        "n_weapons": sum(1 for t in things if t.get("type") in {"Shotgun", "Chaingun"}),
        "n_unique_walls": len(textures),
        "light_min": min(lights) if lights else None,
        "light_max": max(lights) if lights else None,
        "n_pillars": sum(1 for p in props if p.get("type") == "pillar"),
        "part_designs": len(layout.get("part_designs") or []),
    }


def _blob(summary: dict[str, Any], layout: dict[str, Any]) -> str:
    bits = [
        str(summary.get("theme") or ""),
        str(summary.get("brief") or ""),
        "hub" if summary.get("has_hub") else "",
        "lift" if summary.get("has_lift") else "",
        "key " + " ".join(summary.get("locks") or []),
        "closet" if summary.get("has_closet") else "",
        "maze" if summary.get("has_l_room") else "",
        " ".join(r.get("id", "") for r in layout.get("rooms") or []),
    ]
    return " ".join(bits).lower()


def _overlap(query: str, gold: dict[str, Any]) -> float:
    q = set(query.replace(",", " ").split())
    g = " ".join(
        [
            gold.get("title", ""),
            gold.get("excerpt", ""),
            " ".join(gold.get("tags") or []),
        ]
    ).lower()
    gt = set(g.replace(",", " ").split())
    if not q or not gt:
        return 0.0
    return len(q & gt) / max(1, len(q | gt))


def nearest_gold(
    layout: dict[str, Any],
    *,
    k: int = 3,
    gold: list[dict[str, Any]] | None = None,
) -> list[tuple[float, dict[str, Any]]]:
    gold = gold if gold is not None else load_gold()
    summary = summarize_layout(layout)
    q = _blob(summary, layout)
    scored = [(_overlap(q, g), g) for g in gold]
    scored.sort(key=lambda t: -t[0])
    return [(s, g) for s, g in scored[:k] if s > 0]


def _heuristic_pillars(design_report: dict[str, Any] | None) -> dict[str, float | None]:
    out: dict[str, float | None] = {p: None for p in PILLARS}
    if not design_report:
        return out
    cats = (design_report.get("summary") or {}).get("categories") or {}
    for cat, pillar in CAT_TO_PILLAR.items():
        score = (cats.get(cat) or {}).get("score")
        out[pillar] = float(score) if score is not None else None
    return out


def community_critic(
    layout: dict[str, Any],
    *,
    design_report: dict[str, Any] | None = None,
    gold: list[dict[str, Any]] | None = None,
    k: int = 3,
) -> dict[str, Any]:
    """Offline critic: blend heuristic pillars with nearest gold reviews."""
    gold = gold if gold is not None else load_gold()
    summary = summarize_layout(layout)
    neighbors = nearest_gold(layout, k=k, gold=gold)
    heur = _heuristic_pillars(design_report)
    pillars: dict[str, Any] = {}
    for name in PILLARS:
        gold_vals = []
        for sim, g in neighbors:
            cell = (g.get("pillars") or {}).get(name) or {}
            if cell.get("score") is not None:
                gold_vals.append((sim, float(cell["score"])))
        h = heur.get(name)
        if gold_vals:
            wsum = sum(s * v for s, v in gold_vals)
            w = sum(s for s, _ in gold_vals)
            gscore = wsum / w if w else None
        else:
            gscore = None
        if h is None and gscore is None:
            score = None
            method = "unavailable"
        elif h is None:
            score = gscore
            method = "gold"
        elif gscore is None:
            score = h
            method = "heuristic"
        else:
            # Heuristic is capped ~3.5; gold can pull toward community taste.
            score = round(0.55 * h + 0.45 * gscore, 3)
            method = "blend"
        notes = ""
        if neighbors:
            notes = neighbors[0][1].get("excerpt", "")[:180]
        pillars[name] = {
            "score": None if score is None else round(float(score), 3),
            "method": method,
            "notes": notes,
        }

    lessons: list[str] = []
    for _, g in neighbors:
        for lesson in g.get("lessons") or []:
            if lesson not in lessons:
                lessons.append(lesson)

    scored = [p["score"] for p in pillars.values() if p["score"] is not None]
    overall = round(sum(scored) / len(scored), 3) if scored else None
    return {
        "status": "ok",
        "backend": "gold-knn",
        "overall": overall,
        "pillars": pillars,
        "nearest": [
            {
                "id": g.get("id"),
                "title": g.get("title"),
                "source": g.get("source"),
                "similarity": round(sim, 4),
            }
            for sim, g in neighbors
        ],
        "lessons": lessons[:6],
        "layout_summary": summary,
        "feature_tags": sorted(tag_pillars(" ".join(lessons))),
    }


def ollama_critic(
    layout: dict[str, Any],
    *,
    gold: list[dict[str, Any]] | None = None,
    model: str = DEFAULT_MODEL,
    api_base: str = DEFAULT_API,
    k: int = 3,
) -> dict[str, Any]:
    gold = gold if gold is not None else load_gold()
    neighbors = nearest_gold(layout, k=k, gold=gold) or [
        (1.0, g) for g in gold[:k]
    ]
    shots = []
    for _, g in neighbors:
        shots.append(
            {
                "title": g.get("title"),
                "excerpt": g.get("excerpt"),
                "pillars": g.get("pillars"),
            }
        )
    summary = summarize_layout(layout)
    user = (
        "Gold critic cards (style only; do not copy titles):\n"
        + json.dumps(shots, ensure_ascii=False)
        + "\n\nScore this GENERATED DoomLayoutV0 summary on the five pillars. JSON only.\n"
        + json.dumps(summary, ensure_ascii=False)
    )
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": CRITIC_SYSTEM},
            {"role": "user", "content": user},
        ],
        "options": {"temperature": 0.2},
    }
    req = urllib.request.Request(
        api_base.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    raw = json.loads(payload["message"]["content"])
    raw["backend"] = "ollama"
    raw["status"] = "ok"
    raw["layout_summary"] = summary
    raw["nearest"] = [
        {"id": g.get("id"), "title": g.get("title"), "similarity": round(sim, 4)}
        for sim, g in neighbors
    ]
    return raw
