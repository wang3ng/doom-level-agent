"""Holdout tests for the WAD taste judge. Gold cards never enter kNN fit."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from critic.community import load_gold
from critic.taste import (
    apply_vote_fallback,
    overall_taste,
    pillars_to_taste,
    taste_from_text,
    taste_has_score,
)
from critic.wad_eval import evaluate_wad
from train.comments import critic_target
from train.idgames import Review
from train.verified import ROOT
from train.wad_critic import iter_wads

# Left must score higher than right.
WAD_PAIRS = [
    ("Project1", "proto_techbase_v1"),
    ("Project1", "brine_pump_station"),
    ("William", "proto_techbase_v1"),
    ("William", "brine_pump_station"),
    ("nuclear_plant_v0", "proto_techbase_v1"),
    ("Project1", "nuclear_plant_v0"),
]

# Unseen stub. Ranking is only against this file.
HOLDOUT_PAIRS = [
    ("Project1", "proto_two_rooms"),
    ("William", "proto_two_rooms"),
]

# Unseen finished map. Stability check: stays high, and is not a ranking target.
UNSEEN_FULL = ("simple",)


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float:
    return round(_pearson(_ranks(xs), _ranks(ys)), 3)


def _gold_mean(card: dict[str, Any]) -> float | None:
    scores = []
    for cell in (card.get("pillars") or {}).values():
        if isinstance(cell, dict) and cell.get("score") is not None:
            scores.append(float(cell["score"]))
    if not scores:
        return None
    return round(sum(scores) / len(scores), 3)


def _teacher_from_excerpt(card: dict[str, Any]) -> float | None:
    text = str(card.get("excerpt") or "")
    fake = Review(username="gold", text=text, vote=None)
    target = critic_target(fake, None)
    taste = pillars_to_taste(target.get("pillars"))
    extra = taste_from_text(text, vote=target.get("vote"))
    for dim, cell in extra.items():
        if taste[dim]["score"] is None and cell.get("score") is not None:
            taste[dim] = cell
    taste = apply_vote_fallback(taste, vote=None, text=text)
    if not taste_has_score(taste):
        return None
    return overall_taste(taste)


def _index_wads(root: Path | None = None) -> dict[str, Path]:
    return {p.stem: p for p in iter_wads(root)}


def score_named_wads(
    names: list[str], root: Path | None = None
) -> tuple[dict[str, float], dict[str, dict[str, Any]]]:
    wads = _index_wads(root)
    headlines: dict[str, float] = {}
    reports: dict[str, dict[str, Any]] = {}
    for name in names:
        path = wads.get(name)
        if path is None:
            continue
        report = evaluate_wad(path, use_ollama=False)
        reports[name] = report
        headlines[name] = float(report["headline"])
    return headlines, reports


def _pair_rows(
    pairs: list[tuple[str, str]], headlines: dict[str, float]
) -> dict[str, Any]:
    rows = []
    wins = 0
    n = 0
    for left, right in pairs:
        if left not in headlines or right not in headlines:
            continue
        ok = headlines[left] > headlines[right]
        wins += int(ok)
        n += 1
        rows.append(
            {
                "left": left,
                "right": right,
                "left_headline": headlines[left],
                "right_headline": headlines[right],
                "ok": ok,
            }
        )
    return {
        "pairs": rows,
        "accuracy": round(wins / n, 3) if n else 0.0,
        "n": n,
        "wins": wins,
    }


def pairwise_wad_report(root: Path | None = None) -> dict[str, Any]:
    names = sorted({a for a, _ in WAD_PAIRS} | {b for _, b in WAD_PAIRS})
    headlines, reports = score_named_wads(names, root)
    scored = _pair_rows(WAD_PAIRS, headlines)
    return {
        "headlines": headlines,
        "reports": reports,
        **scored,
    }


def holdout_pairwise_report(
    headlines: dict[str, float],
    reports: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    scored = _pair_rows(HOLDOUT_PAIRS, headlines)
    stub_ok = True
    stub_n = 0
    for left, right in HOLDOUT_PAIRS:
        if right != "proto_two_rooms":
            continue
        if left not in headlines or right not in headlines:
            continue
        stub_n += 1
        stub_ok = stub_ok and headlines[left] > headlines[right]
    full_rows = []
    full_ok = True
    for stem in UNSEEN_FULL:
        report = reports.get(stem) or {}
        label = (report.get("completeness") or {}).get("label")
        headline = headlines.get(stem)
        ok = headline is not None and headline >= 4.3 and label == "full"
        full_ok = full_ok and ok
        full_rows.append(
            {"stem": stem, "headline": headline, "label": label, "ok": ok}
        )
    return {
        **scored,
        "stub_ok": stub_ok if stub_n else False,
        "stub_n": stub_n,
        "full_stable": full_ok if full_rows else False,
        "full": full_rows,
    }


def holdout_leak_report(root: Path | None = None) -> dict[str, Any]:
    from critic.wad_model import load_wad_model
    from train.holdout import load_holdout_stems

    stems = load_holdout_stems(root)
    model = load_wad_model() or {}
    blob = " ".join(
        f"{ex.get('id')} {ex.get('title')}" for ex in (model.get("examples") or [])
    ).lower()
    leaked = []
    for stem in stems:
        token = stem.lower()
        if f"wad:{token}" in blob or f" {token} " in f" {blob} ":
            leaked.append(stem)
    return {"stems": sorted(stems), "leaked": leaked, "ok": not leaked}


def gold_spearman_report() -> dict[str, Any]:
    gold = load_gold()
    xs: list[float] = []
    ys: list[float] = []
    rows = []
    for card in gold:
        human = _gold_mean(card)
        if human is None:
            continue
        pred = _teacher_from_excerpt(card)
        if pred is None:
            continue
        xs.append(human)
        ys.append(pred)
        rows.append(
            {
                "title": card.get("title"),
                "gold": human,
                "teacher": pred,
            }
        )
    return {
        "n": len(xs),
        "spearman": spearman(xs, ys) if len(xs) >= 3 else 0.0,
        "rows": rows,
    }


def feedback_grounded(report: dict[str, Any]) -> bool:
    blob = " ".join(
        f"{row.get('evidence')} {row.get('fix')}" for row in report.get("feedback") or []
    ).lower()
    feats = report.get("features") or {}
    n_sec = str(feats.get("n_sectors") or "")
    n_mon = str(feats.get("n_monsters") or "")
    if "osterity" in blob or "labyrinthine" in blob:
        return False
    return (n_sec and n_sec in blob) or (n_mon and n_mon in blob) or "sector" in blob


def evaluate_judge(root: Path | None = None) -> dict[str, Any]:
    root = root or ROOT
    names = sorted(
        {a for a, _ in WAD_PAIRS + HOLDOUT_PAIRS}
        | {b for _, b in WAD_PAIRS + HOLDOUT_PAIRS}
        | set(UNSEEN_FULL)
    )
    headlines, reports = score_named_wads(names, root)
    pair = {"headlines": headlines, **_pair_rows(WAD_PAIRS, headlines)}
    holdout = holdout_pairwise_report(headlines, reports)
    leak = holdout_leak_report(root)
    gold = gold_spearman_report()
    proto = reports.get("proto_techbase_v1") or {}
    brine = reports.get("brine_pump_station") or {}
    project1 = reports.get("Project1") or {}
    gates = {
        "pairwise_ge_90": pair["accuracy"] >= 0.9,
        "generated_below_3_3": all(
            headlines.get(n, 9) < 3.3
            for n in ("proto_techbase_v1", "brine_pump_station")
            if n in headlines
        ),
        "full_at_least_4_3": all(
            headlines.get(n, 0) >= 4.3
            for n in ("Project1", "William")
            if n in headlines
        ),
        "gold_spearman_ge_0_6": gold["spearman"] >= 0.6,
        "proto_feedback_grounded": feedback_grounded(proto) if proto else False,
        "brine_feedback_grounded": feedback_grounded(brine) if brine else False,
        "proto_not_osterity": "osterity"
        not in " ".join(
            str(x.get("fix") or "") for x in (proto.get("feedback") or [])
        ).lower()
        if proto
        else False,
        "holdout_unseen": leak["ok"],
        "holdout_stub_below_full": holdout["stub_ok"],
        "holdout_full_stable": holdout["full_stable"],
    }
    return {
        "pairwise": pair,
        "holdout": holdout,
        "holdout_leak": leak,
        "gold": gold,
        "project1_headline": (project1 or {}).get("headline"),
        "gates": gates,
        "pass": all(gates.values()),
    }
