#!/usr/bin/env python3
"""Fit the WAD taste kNN and write critic SFT from comments + labeled WADs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.wad_critic import build_taste_pack, write_taste_pack  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Train a fun/intrigue/story/design/art critic for any .wad"
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=ROOT / "data" / "train" / "wad_taste.jsonl",
    )
    ap.add_argument(
        "--model",
        type=Path,
        default=ROOT / "data" / "train" / "eval" / "wad_taste_model.json",
    )
    ap.add_argument(
        "--ollama",
        action="store_true",
        help="Force Qwen/Ollama teacher labels (default: auto if Ollama is up)",
    )
    ap.add_argument(
        "--offline",
        action="store_true",
        help="Skip Ollama; comments + geometry only",
    )
    ap.add_argument(
        "--qwen",
        default=None,
        help="Ollama tag (default: CRITIC_MODEL, else a pulled qwen, else qwen3-coder:30b)",
    )
    args = ap.parse_args()
    use_ollama: bool | None
    if args.offline:
        use_ollama = False
    elif args.ollama:
        use_ollama = True
    else:
        use_ollama = None
    records, model = build_taste_pack(
        root=ROOT, use_ollama=use_ollama, ollama_model=args.qwen
    )
    stats = write_taste_pack(records, model, jsonl_path=args.out, model_path=args.model)
    print(json.dumps(stats, indent=2))
    return 0 if records else 1


if __name__ == "__main__":
    raise SystemExit(main())
