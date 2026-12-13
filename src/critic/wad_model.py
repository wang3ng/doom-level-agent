"""kNN taste model over WAD feature vectors. No sklearn; JSON sidecar."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from critic.taste import TASTE, _clamp
from critic.wad_features import FEATURE_KEYS, feature_vector
from train.verified import ROOT

MODEL_PATH = ROOT / "data" / "train" / "eval" / "wad_taste_model.json"


def _euclid(a: list[float], b: list[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def _normalize(vec: list[float], scales: list[float]) -> list[float]:
    return [x / (s or 1.0) for x, s in zip(vec, scales)]


def fit_wad_model(
    examples: list[dict[str, Any]],
    *,
    k: int = 3,
) -> dict[str, Any]:
    if not examples:
        raise ValueError("Need at least one labeled WAD example")
    raw = []
    for ex in examples:
        vec = ex.get("vec") or feature_vector(ex.get("features") or {})
        taste = {}
        src = ex.get("taste") or {}
        for dim in TASTE:
            cell = src.get(dim) or {}
            score = cell.get("score") if isinstance(cell, dict) else cell
            if score is None:
                continue
            taste[dim] = float(score)
        raw.append(
            {
                "id": ex.get("id"),
                "title": ex.get("title"),
                "vec": [float(x) for x in vec],
                "taste": taste,
                "tags": list(ex.get("tags") or []),
            }
        )
    scales = []
    for i in range(len(FEATURE_KEYS)):
        scales.append(max(abs(ex["vec"][i]) for ex in raw) or 1.0)
    stored = []
    for ex in raw:
        stored.append(
            {
                **ex,
                "vec": _normalize(ex["vec"], scales),
            }
        )
    return {
        "feature_keys": list(FEATURE_KEYS),
        "scales": scales,
        "k": k,
        "n": len(stored),
        "examples": stored,
    }


def save_wad_model(model: dict[str, Any], path: Path | None = None) -> Path:
    path = path or MODEL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model, indent=2), encoding="utf-8")
    return path


def load_wad_model(path: Path | None = None) -> dict[str, Any] | None:
    path = path or MODEL_PATH
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def predict_wad_taste(
    feats: dict[str, Any],
    model: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]] | None:
    model = model if model is not None else load_wad_model()
    if not model or not model.get("examples"):
        return None
    scales = list(model.get("scales") or [1.0] * len(FEATURE_KEYS))
    vec = _normalize(feature_vector(feats), scales)
    k = int(model.get("k") or 3)
    ranked = sorted(
        ((_euclid(vec, ex["vec"]), ex) for ex in model["examples"]),
        key=lambda t: t[0],
    )[:k]
    # Inverse-distance weights; identical maps get huge weight.
    weights = []
    for dist, ex in ranked:
        weights.append((1.0 / (dist + 1e-4), ex))
    out: dict[str, dict[str, Any]] = {}
    for dim in TASTE:
        acc = 0.0
        wsum = 0.0
        note = ""
        for w, ex in weights:
            if dim not in (ex.get("taste") or {}):
                continue
            acc += w * float(ex["taste"][dim])
            wsum += w
            if not note:
                note = f"near {ex.get('title') or ex.get('id')}"
        if not wsum:
            continue
        out[dim] = {
            "score": round(_clamp(acc / wsum), 3),
            "notes": note,
            "method": "wad-knn",
        }
    return out or None
