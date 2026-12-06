#!/usr/bin/env python3
"""Build the eval critic index from gold cards + idgames fixtures.

Live Cacoward HTML is often Cloudflare-gated; the catalog JSON is the
offline source of truth for winner titles. Gold reviews stay holdout.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.community import load_gold  # noqa: E402
from train.idgames import load_fixture_files  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "data" / "train" / "eval" / "index.json",
    )
    args = ap.parse_args()

    gold = load_gold()
    files = load_fixture_files(ROOT / "data" / "train" / "fixtures")
    catalog = json.loads(
        (ROOT / "data" / "train" / "eval" / "cacoward_catalog.json").read_text(
            encoding="utf-8"
        )
    )
    n_winners = sum(len(y.get("winners") or []) for y in catalog.get("years", {}).values())
    n_reviews = sum(len(f.reviews) for f in files)
    payload = {
        "gold_n": len(gold),
        "gold_sources": sorted({g.get("source") for g in gold}),
        "cacoward_winners_catalogued": n_winners,
        "idgames_fixture_files": len(files),
        "idgames_fixture_reviews": n_reviews,
        "holdout": True,
        "note": "Gold cards are eval-only. idgames short comments stay in SFT.",
        "gold_ids": [g.get("id") for g in gold],
        "idgames_titles": [f.title for f in files],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
