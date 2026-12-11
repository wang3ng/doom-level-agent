#!/usr/bin/env python3
"""Generate a Stage 1 concept image via william's WebUI (or SVG stub)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline.stage1_image import generate_concept_image, webui_available  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 1 concept image")
    parser.add_argument("brief", nargs="?", default="flooded pump station, yellow key, hub, locked arena")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "screenshots" / "concept.png")
    parser.add_argument("--no-stub", action="store_true", help="Fail if WebUI is unreachable")
    parser.add_argument("--probe", action="store_true", help="Only check whether the API is up")
    args = parser.parse_args()
    if args.probe:
        ok = webui_available()
        print("webui", "up" if ok else "down")
        return 0 if ok else 1
    path = generate_concept_image(args.brief, args.out, allow_stub=not args.no_stub)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
