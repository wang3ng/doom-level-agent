#!/usr/bin/env python3
"""Fit one LoRA. A CUDA fault in this process must not load the next model."""

from __future__ import annotations

import argparse
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.fit_lora import fit  # noqa: E402

STUDENT = "Qwen/Qwen3-0.6B"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=("critic", "generator"), required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "train" / "graph")
    parser.add_argument("--model", default=STUDENT)
    parser.add_argument("--steps", type=int, default=40)
    parser.add_argument("--max-length", type=int, default=768)
    args = parser.parse_args()
    if "1.5B" in args.model or "Coder-1.5" in args.model:
        print(f"refusing {args.model}", file=sys.stderr)
        return 2
    labeled = args.out / "labeled.jsonl"
    rows = [json.loads(line) for line in labeled.read_text(encoding="utf-8").splitlines() if line.strip()]
    train_rows = [row for row in rows if row.get("split") == "train" and not row.get("error")]
    result = fit(
        train_rows,
        kind=args.kind,
        out_dir=args.out / args.kind,
        model_name=args.model,
        steps=args.steps,
        max_length=args.max_length,
    )
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
