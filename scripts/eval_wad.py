#!/usr/bin/env python3
"""Score any classic or UDMF .wad on fun, intrigue, story, design, and art."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.wad_eval import evaluate_wad, format_wad_eval  # noqa: E402


def _iter_wads(args: argparse.Namespace) -> list[Path]:
    if args.wad:
        return [args.wad]
    found: list[Path] = []
    for folder in (ROOT / "data" / "maps", ROOT / "data" / "corpus" / "wads"):
        if folder.is_dir():
            found.extend(
                w
                for w in sorted(folder.glob("*.wad"))
                if w.stem.lower() != "test_map01"
            )
    return found


def main() -> int:
    p = argparse.ArgumentParser(
        description="Evaluate a WAD for fun / intrigue / story / design / art"
    )
    p.add_argument("--wad", type=Path, help="One .wad (default: all maps + corpus wads)")
    p.add_argument("--map", dest="map_name", help="Map lump name (MAP01 / E1M1)")
    p.add_argument(
        "--ollama",
        action="store_true",
        help="Force Qwen/Ollama (default: auto if Ollama is up on william)",
    )
    p.add_argument(
        "--offline",
        action="store_true",
        help="Skip Ollama; comments + geometry kNN only",
    )
    p.add_argument(
        "--qwen",
        default=None,
        help="Ollama tag, e.g. qwen2.5:7b or qwen3-coder:30b",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "data" / "train" / "eval" / "wad_reports",
    )
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args()

    wads = _iter_wads(args)
    if not wads:
        print("No .wad files found", file=sys.stderr)
        return 1
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.offline:
        use_ollama: bool | None = False
    elif args.ollama:
        use_ollama = True
    else:
        use_ollama = None
    batch = []
    worst = 0
    for path in wads:
        report = evaluate_wad(
            path,
            map_name=args.map_name,
            use_ollama=use_ollama,
            model=args.qwen,
        )
        out = args.out_dir / f"{path.stem}.taste.json"
        slim = {k: v for k, v in report.items() if k != "heuristic"}
        out.write_text(json.dumps(slim, indent=2), encoding="utf-8")
        batch.append(
            {
                "wad": path.stem,
                "kind": report["kind"],
                "headline": report["headline"],
                "verdict": report["verdict"],
                "taste": {
                    dim: (report["taste"][dim] or {}).get("score")
                    for dim in report["taste"]
                },
            }
        )
        if not args.quiet:
            print(format_wad_eval(report))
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
