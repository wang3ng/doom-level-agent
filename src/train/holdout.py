"""WAD stems that must never enter kNN fit or taste SFT geometry examples."""

from __future__ import annotations

import json
from pathlib import Path

from train.verified import ROOT

HOLDOUT_PATH = ROOT / "data" / "train" / "eval" / "holdout.json"


def load_holdout_stems(root: Path | None = None) -> set[str]:
    path = (root or ROOT) / "data" / "train" / "eval" / "holdout.json"
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    stems = data.get("stems") if isinstance(data, dict) else data
    return {str(s).lower() for s in (stems or []) if str(s).strip()}
