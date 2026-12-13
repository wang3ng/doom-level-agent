#!/usr/bin/env python3
"""Fetch compact public idgames PWADs (binaries only, no TEXTFILEs)."""

from __future__ import annotations

import sys
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data" / "corpus" / "wads" / "public"
MIRROR = "https://youfailit.net/pub/idgames"
CATALOG = [
    ("levels/doom2/s-u/simple.zip", "simple"),
    ("levels/doom2/s-u/trouble.zip", "trouble"),
    ("levels/doom2/d-f/dickie02.zip", "dickie02"),
    ("levels/doom2/g-i/hero.zip", "hero"),
]


def _get(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": "doom-level-agent/0.2"})
    with urlopen(req, timeout=30) as resp:
        return resp.read()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    n = 0
    for rel, stem in CATALOG:
        url = MIRROR.rstrip("/") + "/" + rel.lstrip("/")
        try:
            blob = _get(url)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL {rel}: {exc}", file=sys.stderr)
            continue
        with zipfile.ZipFile(BytesIO(blob)) as zf:
            wad_infos = [
                i
                for i in zf.infolist()
                if Path(i.filename).name.lower().endswith(".wad")
            ]
            if not wad_infos:
                print(f"FAIL {rel}: no .wad in zip", file=sys.stderr)
                continue
            raw = zf.read(wad_infos[0])
        out = DEST / f"{stem}.wad"
        out.write_bytes(raw)
        print(f"wrote {out} ({len(raw)} bytes) from {rel}")
        n += 1
    return 0 if n else 1


if __name__ == "__main__":
    raise SystemExit(main())
