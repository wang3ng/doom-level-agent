#!/usr/bin/env python3
"""Evaluate a generated layout JSON with the layered critic model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.eval_model import evaluate_layout, format_eval_report  # noqa: E402


def _iter_layouts(args: argparse.Namespace) -> list[Path]:
    if args.all:
        return sorted((ROOT / "data" / "layouts").glob("*.json"))
    return [args.layout]


def main() -> int:
    p = argparse.ArgumentParser(description="Layered eval model for generated maps")
    p.add_argument(
        "--layout",
        type=Path,
        default=ROOT / "data" / "layouts" / "brine_pump_station.json",
    )
    p.add_argument("--all", action="store_true", help="Score every data/layouts/*.json")
    p.add_argument("--ollama", action="store_true", help="Use local Ollama critic")
    p.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "data" / "train" / "eval" / "reports",
    )
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    batch = []
    worst = 0
    for path in _iter_layouts(args):
        layout = json.loads(path.read_text(encoding="utf-8"))
        report = evaluate_layout(layout, use_ollama=args.ollama)
        out = args.out_dir / f"{path.stem}.eval.json"
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        batch.append(
            {
                "layout": path.stem,
                "headline": report["headline"],
                "verdict": report["verdict"],
                "layers": report["layers"],
            }
        )
        if not args.quiet:
            print(format_eval_report(report))
            print(f"Wrote {out}\n")
        if report["verdict"] == "fail":
            worst = max(worst, 2)
        elif report["verdict"] == "weak":
            worst = max(worst, 0)
    index = args.out_dir / "index.json"
    index.write_text(json.dumps({"n": len(batch), "maps": batch}, indent=2), encoding="utf-8")
    if args.quiet:
        print(json.dumps({"n": len(batch), "maps": batch}, indent=2))
    else:
        print(f"index: {index}")
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
