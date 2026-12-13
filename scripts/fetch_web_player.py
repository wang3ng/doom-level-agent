#!/usr/bin/env python3
"""Download GZDoom WASM (ZDoomWeb) and Freedoom Phase 2 into web/player/."""

from __future__ import annotations

import io
import json
import ssl
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "web" / "player"
WAD_DIR = PLAYER / "wad"
MAPS = ROOT / "web" / "maps"
DATA_MAPS = ROOT / "data" / "maps"

DIST_API = "https://api.github.com/repos/nbarkhina/ZDoomWeb/contents/dist"
RAW = "https://raw.githubusercontent.com/nbarkhina/ZDoomWeb/master/dist/"
FREEDOOM_ZIP = "https://github.com/freedoom/freedoom/releases/download/v0.13.0/freedoom-0.13.0.zip"

ENGINE_FILES = (
    "bootstrap.min.css",
    "gzdoom.data",
    "gzdoom.ini",
    "gzdoom.js",
    "gzdoom.wasm",
    "index.html",
    "mods.js",
    "script.js",
    "settings.js",
    "wads.js",
)

MAP_NAMES = (
    "brine_pump_station.wad",
    "nuclear_plant_v0.wad",
    "proto_techbase_v1.wad",
    "proto_two_rooms.wad",
    "demo.wad",
)


def _get(url: str) -> bytes:
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "doom-level-agent-fetch/1.0"})
    with urllib.request.urlopen(req, context=ctx, timeout=600) as resp:
        return resp.read()


def fetch_engine() -> None:
    PLAYER.mkdir(parents=True, exist_ok=True)
    listing = {item["name"]: item for item in json.loads(_get(DIST_API).decode("utf-8"))}
    for name in ENGINE_FILES:
        dest = PLAYER / name
        meta = listing.get(name)
        if dest.exists() and meta and dest.stat().st_size == meta.get("size"):
            print(f"keep {name}", flush=True)
            continue
        print(f"get {name}", flush=True)
        data = _get(RAW + name)
        dest.write_bytes(data)


def fetch_freedoom() -> None:
    WAD_DIR.mkdir(parents=True, exist_ok=True)
    target = WAD_DIR / "freedoom2.wad"
    if target.exists() and target.stat().st_size > 10_000_000:
        print("keep freedoom2.wad", flush=True)
        return
    print("get freedoom-0.13.0.zip", flush=True)
    blob = _get(FREEDOOM_ZIP)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        member = next(n for n in zf.namelist() if n.lower().endswith("freedoom2.wad"))
        target.write_bytes(zf.read(member))
    print(f"wrote {target} ({target.stat().st_size} bytes)", flush=True)


def copy_maps() -> None:
    MAPS.mkdir(parents=True, exist_ok=True)
    for name in MAP_NAMES:
        src = DATA_MAPS / name
        if not src.exists():
            print(f"skip missing {name}", flush=True)
            continue
        dest = MAPS / name
        dest.write_bytes(src.read_bytes())
        print(f"map {name}", flush=True)


def write_launcher_settings() -> None:
    """settings.js reads ?file= from the query string so the showcase can pick a PWAD."""
    (PLAYER / "settings.js").write_text(
        """\
var params = new URLSearchParams(window.location.search);
var mapFile = params.get("file") || "";
var GZDOOMSETTINGS = {
    CLOUDSAVEURL: "",
    WADURL: "wad/freedoom2.wad",
    MODURLS: mapFile
};
window.GZDOOMSETTINGS = GZDOOMSETTINGS;

function postLoad() {
    if (window["myApp"] == null) return;
    window["myApp"].modReplacementHook = function () {};
    window["myApp"].gzDoomIniHook = function (text) {
        return text;
    };
}
window.postLoad = postLoad;
""",
        encoding="utf-8",
    )
    print("wrote settings.js launcher", flush=True)


def main() -> int:
    fetch_engine()
    fetch_freedoom()
    copy_maps()
    write_launcher_settings()
    print("web player ready", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
