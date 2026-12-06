"""Evaluate any classic or UDMF PWAD on fun / intrigue / story / design / art."""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from critic.ollama_client import (
    DEFAULT_API,
    ollama_reachable,
    parse_ollama_json,
    pick_critic_model,
)
from critic.feedback import (
    cite_failed_full_map,
    feedback_from_features,
    lessons_from_feedback,
)
from critic.taste import (
    HEADLINE_W,
    TASTE,
    WAD_TASTE_SYSTEM,
    blend_taste,
    load_taste_bank,
    nearest_taste,
    overall_taste,
    rank_taste,
    verdict_from_overall,
    wad_completeness,
    wad_taste_heuristics,
)
from critic.wad_features import extract_wad_features
from critic.wad_model import load_wad_model, predict_wad_taste


def evaluate_wad(
    path: Path | str,
    *,
    map_name: str | None = None,
    use_ollama: bool | None = None,
    model: str | None = None,
    model_path: Path | None = None,
) -> dict[str, Any]:
    path = Path(path)
    feats = extract_wad_features(path, map_name=map_name)
    bank = load_taste_bank()
    ranked = rank_taste(feats, bank=bank)
    neighbors = nearest_taste(feats, bank=bank)
    heur = wad_taste_heuristics(feats)
    completeness = wad_completeness(feats)
    knn = predict_wad_taste(
        feats, load_wad_model(model_path) if model_path else load_wad_model()
    )
    llm = None
    ollama_error = None
    ollama_model = None
    if use_ollama is None:
        use_ollama = ollama_reachable()
    if use_ollama:
        try:
            ollama_model = pick_critic_model(requested=model)
            llm = ollama_wad_taste(feats, ranked[:4], model=ollama_model)
        except Exception as exc:  # noqa: BLE001
            ollama_error = str(exc)
            llm = None
    taste = blend_taste(
        heur,
        neighbors,
        model_taste=knn,
        completeness=completeness["score"],
        query_title=str(feats.get("title") or path.stem),
    )
    if llm is not None:
        backend = f"qwen-notes:{ollama_model}"
        for dim in TASTE:
            note = (llm.get(dim) or {}).get("notes")
            if note:
                taste[dim]["notes"] = str(note)[:180]
    elif ollama_error:
        backend = "comments+wad (ollama-fallback)"
    else:
        backend = "comments+wad"

    overall = overall_taste(taste)
    verdict = verdict_from_overall(overall)
    nearest = [
        {
            "id": c.get("id"),
            "title": c.get("title"),
            "source": c.get("source"),
            "similarity": round(sim, 4),
            "excerpt": (c.get("excerpt") or "")[:180],
        }
        for sim, c in ranked[:4]
    ]
    feedback = cite_failed_full_map(
        feedback_from_features(feats, completeness),
        taste=taste,
        neighbors=neighbors,
        completeness=completeness,
        query_title=str(feats.get("title") or path.stem),
    )
    extra = (llm or {}).get("_feedback") if isinstance(llm, dict) else None
    if extra:
        feedback = _merge_qwen_feedback(feedback, extra, feats)
    lessons = lessons_from_feedback(feedback)
    report = {
        "wad": str(path),
        "map": feats.get("map"),
        "kind": feats.get("kind"),
        "verdict": verdict,
        "headline": overall,
        "completeness": completeness,
        "feedback": feedback,
        "taste": {dim: taste[dim] for dim in TASTE},
        "weights": HEADLINE_W,
        "backend": backend,
        "ollama_model": ollama_model,
        "features": {
            k: feats.get(k)
            for k in (
                "title",
                "n_sectors",
                "n_linedefs",
                "n_things",
                "n_monsters",
                "n_weapons",
                "n_keys",
                "n_secrets",
                "n_unique_walls",
                "n_unique_flats",
                "light_span",
                "height_span",
                "player_starts",
                "reached_exit",
                "path_length",
                "tags",
            )
        },
        "nearest_comments": nearest,
        "lessons": lessons,
        "heuristic": heur,
        "wad_knn": knn,
        "qwen": llm,
        "ollama_error": ollama_error,
    }
    report["text"] = format_wad_eval(report)
    return report


def ollama_wad_taste(
    feats: dict[str, Any],
    neighbors: list[tuple[float, dict[str, Any]]],
    *,
    model: str | None = None,
    api_base: str = DEFAULT_API,
) -> dict[str, Any]:
    model = pick_critic_model(api_base=api_base, requested=model)
    shots = []
    for _, c in neighbors:
        shots.append(
            {
                "title": c.get("title"),
                "excerpt": c.get("excerpt"),
                "taste": c.get("taste"),
            }
        )
    summary = {
        k: feats.get(k)
        for k in (
            "map",
            "kind",
            "n_sectors",
            "n_monsters",
            "n_weapons",
            "n_keys",
            "n_secrets",
            "n_unique_walls",
            "light_span",
            "height_span",
            "tags",
            "blob",
        )
    }
    user = (
        "Player comments (style only; do not copy titles):\n"
        + json.dumps(shots, ensure_ascii=False)
        + "\n\nRewrite NOTES for this WAD. Cite sector/monster/texture/path counts from geometry.\n"
        "You may add at most 3 extra feedback items. Do NOT output a headline; scores are calibrated elsewhere.\n"
        + json.dumps(summary, ensure_ascii=False)
    )
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": WAD_TASTE_SYSTEM},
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
    timeout = int(os.environ.get("OLLAMA_TIMEOUT", "180"))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    raw = parse_ollama_json((payload.get("message") or {}).get("content"))
    taste = raw.get("taste") or raw
    out = {}
    for dim in TASTE:
        cell = taste.get(dim) or {}
        if not isinstance(cell, dict):
            cell = {"score": cell, "notes": ""}
        notes = cell.get("notes") or ""
        score = cell.get("score")
        if score is None and not notes:
            continue
        out[dim] = {
            "score": None if score is None else float(score),
            "notes": notes,
            "method": f"qwen:{model}",
        }
    extra_fb = raw.get("feedback")
    if isinstance(extra_fb, list):
        out["_feedback"] = extra_fb[:3]
    if len([d for d in TASTE if out.get(d, {}).get("notes")]) < 1 and not out.get("_feedback"):
        raise ValueError(f"Qwen notes JSON empty: {sorted(out)}")
    for dim in TASTE:
        out.setdefault(dim, {"score": None, "notes": "", "method": f"qwen:{model}"})
    return out


def _merge_qwen_feedback(
    feedback: list[dict[str, Any]],
    extra: list[Any],
    feats: dict[str, Any],
) -> list[dict[str, Any]]:
    out = list(feedback)
    for row in extra:
        if not isinstance(row, dict):
            continue
        evidence = str(row.get("evidence") or "")
        fix = str(row.get("fix") or "")
        if not evidence or not fix:
            continue
        if not any(ch.isdigit() for ch in evidence):
            continue
        if "osterity" in (evidence + fix).lower():
            continue
        item = {
            "axis": str(row.get("axis") or "design"),
            "severity": str(row.get("severity") or "polish"),
            "evidence": evidence[:180],
            "fix": fix[:220],
        }
        if item not in out:
            out.append(item)
        if len(out) >= 8:
            break
    return out


def format_wad_eval(report: dict[str, Any]) -> str:
    name = report.get("map") or Path(str(report.get("wad") or "?")).stem
    lines = [
        f"WAD taste {name}: headline {report.get('headline')}/5  "
        f"verdict={report.get('verdict')}  ({report.get('backend')})",
        "  "
        + "  ".join(
            f"{dim}={(report.get('taste') or {}).get(dim, {}).get('score')}"
            for dim in TASTE
        ),
        "",
    ]
    feats = report.get("features") or {}
    lines.append(
        f"  geometry: {feats.get('n_sectors')} sectors, "
        f"{feats.get('n_monsters')} monsters, {feats.get('n_keys')} keys, "
        f"{feats.get('n_unique_walls')} wall textures, "
        f"kind={report.get('kind')}"
    )
    comp = report.get("completeness") or {}
    if comp:
        lines.append(
            f"  completeness: {comp.get('score')} ({comp.get('label')})  "
            "full maps score high; straightforward stubs stay low"
        )
    if report.get("ollama_model"):
        lines.append(f"  qwen: {report['ollama_model']}")
    lines.append("")
    feedback = report.get("feedback") or []
    if feedback:
        lines.append("Feedback (this map's geometry, not analog paste):")
        for row in feedback:
            lines.append(
                f"  - [{row.get('axis')}/{row.get('severity')}] {row.get('evidence')}"
            )
            lines.append(f"      fix: {row.get('fix')}")
        lines.append("")
    nearest = report.get("nearest_comments") or []
    if nearest:
        lines.append("Related community takes (style only):")
        for n in nearest:
            lines.append(
                f"  - {n.get('title')} ({n.get('source')}) sim={n.get('similarity')}"
            )
            if n.get("excerpt"):
                lines.append(f"    {n['excerpt']}")
        lines.append("")
    lessons = report.get("lessons") or []
    if lessons:
        lines.append("Lessons:")
        for lesson in lessons:
            lines.append(f"  - {lesson}")
        lines.append("")
    return "\n".join(lines)
