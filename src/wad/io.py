"""Detect classic vs UDMF PWADs and read TEXTMAP lumps."""

from __future__ import annotations

from pathlib import Path

from .classic import read_wad_lumps, _is_map_marker


def wad_kind(path: Path | str) -> str:
    lumps = read_wad_lumps(path)
    if any(L.name.upper() == "TEXTMAP" for L in lumps):
        return "udmf"
    return "classic"


def list_map_names(path: Path | str) -> list[str]:
    lumps = read_wad_lumps(path)
    names: list[str] = []
    for i, L in enumerate(lumps):
        if L.name.upper() == "TEXTMAP":
            # previous empty marker is the map name
            if i and _is_map_marker(lumps[i - 1].name):
                names.append(lumps[i - 1].name)
            elif not names:
                names.append("MAP01")
        elif _is_map_marker(L.name) and L.data == b"":
            names.append(L.name)
    # unique preserve order
    out: list[str] = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def read_textmap(path: Path | str, map_name: str | None = None) -> str:
    lumps = read_wad_lumps(path)
    if map_name:
        for i, L in enumerate(lumps):
            if L.name.upper() == map_name.upper() and i + 1 < len(lumps):
                nxt = lumps[i + 1]
                if nxt.name.upper() == "TEXTMAP":
                    return nxt.data.decode("utf-8", errors="replace")
        raise ValueError(f"No TEXTMAP for {map_name} in {path}")
    for L in lumps:
        if L.name.upper() == "TEXTMAP":
            return L.data.decode("utf-8", errors="replace")
    raise ValueError(f"No TEXTMAP lump in {path}")
