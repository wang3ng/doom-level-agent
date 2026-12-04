"""Train a WAD taste critic from comments + labeled WADs. Gold stays eval-time kNN."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from critic.ollama_client import ollama_reachable, pick_critic_model
from critic.taste import (
    TASTE,
    WAD_TASTE_SYSTEM,
    blend_taste,
    load_taste_bank,
    nearest_taste,
    overall_taste,
    pillars_to_taste,
    taste_from_text,
    wad_completeness,
    wad_taste_heuristics,
)
from critic.wad_eval import ollama_wad_taste
from critic.wad_features import extract_wad_features
from critic.wad_model import fit_wad_model, save_wad_model
from train.comments import critic_target
from train.community_harvest import load_community_reviews
from train.idgames import Review, load_fixture_files
from train.sft import ChatRecord, dumps_json, dump_jsonl
from train.verified import ROOT

TASTE_TASK = "taste"


def comment_bank() -> list[dict[str, Any]]:
    """Harvested player comments — gold cards stay eval-time holdout."""
    return [c for c in load_taste_bank() if str(c.get("split")) != "gold"]

HINT_TO_PILLAR = {
    "navigation": "navigation",
    "pacing": "pacing",
    "mechanics": "mechanics",
    "affordances": "affordances",
    "narrative": "narrative",
}


def _hint_score(text: str) -> float:
    blob = text.lower()
    if any(w in blob for w in ("weak", "confusing", "ugly", "cramped", "boring")):
        return 2.4
    if any(w in blob for w in ("excellent", "strong", "clear", "balanced", "landmark")):
        return 3.8
    return 3.5


def taste_from_card(card: dict[str, Any]) -> dict[str, dict[str, Any]]:
    hints = card.get("rubric_hints") or card.get("rubric_design") or {}
    pillars: dict[str, Any] = {}
    for key, pillar in HINT_TO_PILLAR.items():
        text = hints.get(key) or hints.get(pillar)
        if not text:
            continue
        pillars[pillar] = {"score": _hint_score(str(text)), "notes": str(text)[:180]}
    taste = pillars_to_taste(pillars)
    path_score = card.get("critical_path_score")
    if path_score is not None and taste["design"]["score"] is None:
        taste["design"] = {
            "score": float(path_score),
            "notes": "corpus critical-path score",
        }
    return taste


def iter_wads(root: Path | None = None) -> list[Path]:
    root = root or ROOT
    found: list[Path] = []
    skip = {"test_map01"}
    for folder in (root / "data" / "maps", root / "data" / "corpus" / "wads"):
        if not folder.is_dir():
            continue
        for wad in sorted(folder.glob("*.wad")):
            if wad.stem.lower() in skip:
                continue
            found.append(wad)
    return found


def load_card_for_wad(wad: Path, root: Path | None = None) -> dict[str, Any] | None:
    root = root or ROOT
    stem = wad.stem.lower()
    cards_dir = root / "data" / "corpus" / "cards"
    if not cards_dir.is_dir():
        return None
    for path in cards_dir.glob("*.json"):
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        src = str(card.get("source_wad") or "").lower()
        if path.stem.lower() == stem or stem in src:
            return card
    return None


def labeled_wad_example(
    wad: Path,
    root: Path | None = None,
    *,
    use_ollama: bool = False,
    ollama_model: str | None = None,
) -> dict[str, Any]:
    root = root or ROOT
    feats = extract_wad_features(wad)
    heur = wad_taste_heuristics(feats)
    fullness = wad_completeness(feats)["score"]
    card = load_card_for_wad(wad, root)
    card_taste = taste_from_card(card) if card else None
    neighbors = nearest_taste(feats, bank=comment_bank())
    llm = None
    if use_ollama:
        try:
            llm = ollama_wad_taste(feats, neighbors, model=ollama_model)
        except Exception:  # noqa: BLE001
            llm = None
    if card_taste and any((card_taste[d].get("score") is not None) for d in TASTE):
        taste = blend_taste(
            heur,
            neighbors,
            model_taste=card_taste,
            llm_taste=llm,
            completeness=fullness,
        )
        source = "card+comments+qwen" if llm else "card+comments"
    else:
        taste = blend_taste(heur, neighbors, llm_taste=llm, completeness=fullness)
        source = "comments+qwen" if llm else "comments+heuristic"
    return {
        "id": f"wad:{wad.stem}",
        "title": wad.stem,
        "wad": str(wad),
        "features": feats,
        "vec": None,
        "tags": list(feats.get("tags") or []),
        "taste": {dim: {"score": taste[dim]["score"], "notes": taste[dim].get("notes", "")} for dim in TASTE},
        "source": source,
        "card_id": (card or {}).get("id"),
    }


def comment_taste_records(
    *,
    fixtures_dir: Path | None = None,
) -> list[ChatRecord]:
    fixtures_dir = fixtures_dir or (ROOT / "data" / "train" / "fixtures")
    rows: list[ChatRecord] = []
    for rec in load_fixture_files(fixtures_dir):
        stem = (rec.filename or rec.title or "file").replace(".zip", "")
        for i, rev in enumerate(rec.reviews):
            target = critic_target(rev, rec)
            taste = pillars_to_taste(target.get("pillars"))
            extra = taste_from_text(rev.text, vote=rev.vote)
            for dim in TASTE:
                if taste[dim]["score"] is None and extra[dim]["score"] is not None:
                    taste[dim] = extra[dim]
            assistant = {
                "taste": taste,
                "overall": overall_taste(taste),
                "verdict": "pass"
                if (overall_taste(taste) or 0) >= 3.5
                else ("weak" if (overall_taste(taste) or 0) >= 2.4 else "fail"),
                "lessons": target.get("lessons") or [],
            }
            user = (
                f"idgames file: {rec.title} ({rec.filename})\n"
                f"author: {rec.author}\n"
                f"description: {rec.description}\n"
                f"player comment ({rev.username}, vote={rev.vote}): {rev.text}\n"
                "Score fun, intrigue, story, design, art. JSON only."
            )
            rows.append(
                ChatRecord(
                    id=f"taste:{stem}:comment:{i}",
                    source="community",
                    task=TASTE_TASK,
                    messages=[
                        {"role": "system", "content": WAD_TASTE_SYSTEM},
                        {"role": "user", "content": user},
                        {"role": "assistant", "content": dumps_json(assistant)},
                    ],
                    meta={"filename": rec.filename, "lessons": assistant["lessons"]},
                )
            )
    for row in load_community_reviews():
        fake = Review(username=row["username"], text=row["text"], vote=row.get("vote"))
        target = critic_target(fake, None)
        taste = pillars_to_taste(target.get("pillars"))
        extra = taste_from_text(row["text"], vote=row.get("vote"))
        for dim in TASTE:
            if taste[dim]["score"] is None and extra[dim]["score"] is not None:
                taste[dim] = extra[dim]
        assistant = {
            "taste": taste,
            "overall": overall_taste(taste),
            "verdict": "pass"
            if (overall_taste(taste) or 0) >= 3.5
            else ("weak" if (overall_taste(taste) or 0) >= 2.4 else "fail"),
            "lessons": target.get("lessons") or [],
        }
        user = (
            f"community review of {row['title']} ({row['source']})\n"
            f"player comment ({row['username']}, vote={row.get('vote')}): {row['text']}\n"
            "Score fun, intrigue, story, design, art. JSON only."
        )
        rows.append(
            ChatRecord(
                id=f"taste:harvest:{row['id']}",
                source="community",
                task=TASTE_TASK,
                messages=[
                    {"role": "system", "content": WAD_TASTE_SYSTEM},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": dumps_json(assistant)},
                ],
                meta={"url": row.get("url"), "lessons": assistant["lessons"]},
            )
        )
    return rows


def wad_taste_records(
    *,
    root: Path | None = None,
    examples: list[dict[str, Any]] | None = None,
) -> list[ChatRecord]:
    root = root or ROOT
    examples = examples if examples is not None else [
        labeled_wad_example(w, root) for w in iter_wads(root)
    ]
    bank = comment_bank()
    rows: list[ChatRecord] = []
    for ex in examples:
        feats = ex.get("features") or {}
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
            )
        }
        neighbors = nearest_taste(feats, bank=bank)
        shots = [
            {
                "title": c.get("title"),
                "excerpt": c.get("excerpt"),
                "taste": c.get("taste"),
            }
            for _, c in neighbors
        ]
        user = (
            "Player comments (style only):\n"
            + dumps_json(shots)
            + "\nWAD geometry:\n"
            + dumps_json(summary)
            + "\nScore fun, intrigue, story, design, art. JSON only."
        )
        assistant = {
            "taste": ex["taste"],
            "overall": overall_taste(ex["taste"]),
            "verdict": "pass"
            if overall_taste(ex["taste"]) >= 3.5
            else ("weak" if overall_taste(ex["taste"]) >= 2.4 else "fail"),
            "lessons": [],
        }
        rows.append(
            ChatRecord(
                id=ex["id"],
                source=ex.get("source") or "wad",
                task=TASTE_TASK,
                messages=[
                    {"role": "system", "content": WAD_TASTE_SYSTEM},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": dumps_json(assistant)},
                ],
                meta={"wad": ex.get("wad"), "tags": ex.get("tags") or []},
            )
        )
    return rows


def build_taste_pack(
    *,
    root: Path | None = None,
    use_ollama: bool | None = None,
    ollama_model: str | None = None,
) -> tuple[list[ChatRecord], dict[str, Any]]:
    root = root or ROOT
    if use_ollama is None:
        use_ollama = ollama_reachable()
    model_name = pick_critic_model(requested=ollama_model) if use_ollama else None
    examples = [
        labeled_wad_example(
            w, root, use_ollama=bool(use_ollama), ollama_model=model_name
        )
        for w in iter_wads(root)
    ]
    records = comment_taste_records() + wad_taste_records(root=root, examples=examples)
    model = fit_wad_model(
        [
            {
                "id": ex["id"],
                "title": ex["title"],
                "features": ex["features"],
                "taste": ex["taste"],
                "tags": ex["tags"],
            }
            for ex in examples
        ]
    )
    return records, model


def write_taste_pack(
    records: list[ChatRecord],
    model: dict[str, Any],
    *,
    jsonl_path: Path | None = None,
    model_path: Path | None = None,
) -> dict[str, Any]:
    jsonl_path = jsonl_path or (ROOT / "data" / "train" / "wad_taste.jsonl")
    dump_jsonl(records, jsonl_path)
    saved = save_wad_model(model, model_path)
    stats = {
        "n_records": len(records),
        "n_model_examples": model.get("n"),
        "jsonl": str(jsonl_path),
        "model": str(saved),
        "by_task": {"taste": len(records)},
    }
    stats_path = jsonl_path.with_name("wad_taste_stats.json")
    stats_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    stats["stats"] = str(stats_path)
    return stats
