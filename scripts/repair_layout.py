#!/usr/bin/env python3
"""Run verifier-guided repair (R1–R4) on a layout JSON and write a trace."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline.repair_loop import run_repair, write_repair_trace  # noqa: E402
from pipeline.stage2_layout import revise_layout  # noqa: E402
from pipeline.validate import validate_layout  # noqa: E402


def _ollama_reviser(layout, brief, fault, *, metrics=None):
    return revise_layout(layout, brief, fault, metrics=metrics)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--layout", type=Path, required=True)
    ap.add_argument("--brief", type=str, default="")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument(
        "--out-trace",
        type=Path,
        default=None,
        help="Default: data/scores/<layout_stem>.repair.json",
    )
    ap.add_argument(
        "--out-layout",
        type=Path,
        default=None,
        help="Optional path for the repaired layout JSON",
    )
    ap.add_argument(
        "--ollama",
        action="store_true",
        help="Call william/local Ollama for needs_model faults (not for CI)",
    )
    ap.add_argument(
        "--local-only",
        action="store_true",
        help="Never call a model (default when --ollama is off)",
    )
    args = ap.parse_args()

    layout = json.loads(args.layout.read_text(encoding="utf-8"))
    brief = args.brief or str(layout.get("brief") or layout.get("name") or args.layout.stem)
    stem = args.layout.stem
    out_trace = args.out_trace or (ROOT / "data" / "scores" / f"{stem}.repair.json")

    reviser = None
    local_only = True
    if args.ollama:
        local_only = False

        def reviser(layout_r, brief_r, fault_r):  # noqa: ANN001
            from critic.layers import layered_metrics

            return _ollama_reviser(
                layout_r, brief_r, fault_r, metrics=layered_metrics(layout_r)
            )

    repaired, trace = run_repair(
        layout,
        brief,
        rounds=args.rounds,
        reviser=reviser,
        local_only=local_only or not args.ollama,
    )
    write_repair_trace(trace, out_trace)
    if args.out_layout:
        args.out_layout.parent.mkdir(parents=True, exist_ok=True)
        args.out_layout.write_text(json.dumps(repaired, indent=2), encoding="utf-8")

    errs = validate_layout(repaired)
    final = trace.get("final") or {}
    print(f"trace: {out_trace}")
    print(f"accepted_rounds: {trace.get('accepted_count')}")
    print(f"remaining: {final.get('remaining_faults')}")
    if errs:
        print(f"schema_warnings: {errs[:5]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
