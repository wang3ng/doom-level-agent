#!/usr/bin/env python3
"""Holdout judge eval: pairwise WAD ranking + Spearman vs gold excerpts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.judge_eval import evaluate_judge  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Evaluate the WAD taste judge on pairwise ranking and gold Spearman"
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "data" / "train" / "eval" / "judge_report.json",
    )
    args = ap.parse_args()
    report = evaluate_judge(ROOT)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    slim = dict(report)
    args.out.write_text(json.dumps(slim, indent=2), encoding="utf-8")
    print(json.dumps(slim, indent=2))
    print(f"Wrote {args.out}")
    return 0 if report.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
