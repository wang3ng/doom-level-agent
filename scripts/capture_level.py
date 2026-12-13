#!/usr/bin/env python3
"""Capture GZDoom/UZDoom screenshots for a PWAD into data/screenshots/<map>/."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _engine() -> Path | None:
    candidates = [
        ROOT / "doom" / "uzdoom.exe",
        ROOT / "doom" / "gzdoom.exe",
        Path(shutil.which("gzdoom") or ""),
        Path(shutil.which("uzdoom") or ""),
    ]
    for path in candidates:
        if path and path.exists():
            return path
    return None


def _iwad() -> Path | None:
    for name in ("Doom2.wad", "doom2.wad", "freedoom2.wad"):
        for folder in (ROOT, ROOT / "doom", ROOT / "web" / "player" / "wad"):
            path = folder / name
            if path.exists():
                return path
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wad", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--seconds", type=float, default=3.0, help="How long to leave the engine up")
    args = ap.parse_args()

    engine = _engine()
    iwad = _iwad()
    if not engine:
        print("no gzdoom/uzdoom found", file=sys.stderr)
        return 1
    if not iwad:
        print("no IWAD found", file=sys.stderr)
        return 1
    if not args.wad.exists():
        print(f"missing wad {args.wad}", file=sys.stderr)
        return 1

    stem = args.wad.stem
    out_dir = args.out or (ROOT / "data" / "screenshots" / stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    # +screenshot dumps into the working directory for many ports
    cwd = out_dir
    cmd = [
        str(engine),
        "-iwad",
        str(iwad),
        "-file",
        str(args.wad.resolve()),
        "-nosound",
        "-nomusic",
        "+map",
        "MAP01",
        "+screenshot",
        "+wait",
        "35",
        "+screenshot",
        "+quit",
    ]
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(max(args.seconds, 1.0))
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except OSError as exc:
        print(f"launch failed: {exc}", file=sys.stderr)
        return 1

    shots = list(out_dir.glob("*.png")) + list(out_dir.glob("*.jpg"))
    print(f"out={out_dir} shots={len(shots)}")
    return 0 if shots else 2


if __name__ == "__main__":
    raise SystemExit(main())
