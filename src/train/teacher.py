"""Ask william's Ollama coder for a layout. The Python grader remains the labeler."""

from __future__ import annotations

import json
import re
import subprocess
import urllib.request
from typing import Any

TEACHER_SYSTEM = """You output one Doom room graph as JSON and nothing else. No x or y coordinates.
Keys: name, rooms, links, things.
rooms: id, role, w, h, floor. role is start, hub, key, arena, exit, choke, or optional. w and h are multiples of 64 and at least 128. Use one start, one hub, one key room, one arena, and one exit.
links: a, b, kind, and optional lock. kind is corridor, door, open, or lift. lock is blue, yellow, or red, and only after the key room. A floor change above 24 is kind lift.
things: type and room. type is Player1Start, Shotgun, Zombieman, ShotgunGuy, Imp, BlueCard, YellowCard, RedCard, or ExitSwitch. Put Player1Start and Shotgun in the start room, the card in the key room, and ExitSwitch in the exit room.
"""


_ROOT = {"name", "theme", "brief", "objective_room", "rooms", "connections", "props", "things"}
_ROOM_INT = ("x", "y", "w", "h", "floor_height", "ceiling_height", "light", "light_special", "wing_w", "wing_h")
_SHAPES = {"rect", "narrow", "wide", "L", "U", "alcove", "arena", "hub", "dogleg"}
_KINDS = {"corridor", "door", "open", "lift"}
_LOCKS = {"blue", "yellow", "red"}
_THING_TYPES = {
    "Player1Start",
    "Zombieman",
    "ShotgunGuy",
    "Imp",
    "HealthBonus",
    "Clip",
    "Shotgun",
    "ArmorBonus",
    "BlueCard",
    "YellowCard",
    "RedCard",
    "ExitSwitch",
}
_THING_ALIAS = {
    "player": "Player1Start",
    "player1": "Player1Start",
    "player1start": "Player1Start",
    "start": "Player1Start",
    "exit": "ExitSwitch",
    "exitswitch": "ExitSwitch",
    "switch": "ExitSwitch",
    "zombie": "Zombieman",
    "zombieman": "Zombieman",
    "shotgun": "Shotgun",
    "shotgunner": "ShotgunGuy",
    "shotgunguy": "ShotgunGuy",
    "imp": "Imp",
    "bluecard": "BlueCard",
    "bluekey": "BlueCard",
    "yellowcard": "YellowCard",
    "yellowkey": "YellowCard",
    "redcard": "RedCard",
    "redkey": "RedCard",
}


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _endpoint(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("id") or value.get("name") or "")
    if value is None:
        return ""
    return str(value)


def coerce_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Map common teacher mistakes onto DoomLayoutV0 before the grader runs."""
    out = {k: v for k, v in layout.items() if k in _ROOT}
    name = out.get("name")
    out["name"] = name.strip()[:64] if isinstance(name, str) and name.strip() else "teacher_layout"
    rooms: list[dict[str, Any]] = []
    for room in out.get("rooms") or []:
        if not isinstance(room, dict) or not room.get("id"):
            continue
        item: dict[str, Any] = {"id": str(room["id"])}
        for key in _ROOM_INT:
            number = _as_int(room.get(key))
            if number is not None:
                item[key] = number
        item["w"] = max(64, int(item.get("w", 128)))
        item["h"] = max(64, int(item.get("h", 128)))
        for key in ("floor_flat", "ceil_flat", "wall_texture", "role", "design"):
            if isinstance(room.get(key), str):
                item[key] = room[key]
        if room.get("shape") in _SHAPES:
            item["shape"] = room["shape"]
        if room.get("wing_side") in {"north", "south", "east", "west"}:
            item["wing_side"] = room["wing_side"]
        rooms.append(item)
    out["rooms"] = rooms
    ids = {room["id"] for room in rooms}
    connections: list[dict[str, Any]] = []
    for conn in out.get("connections") or []:
        if not isinstance(conn, dict):
            continue
        a, b = _endpoint(conn.get("a")), _endpoint(conn.get("b"))
        if a not in ids or b not in ids:
            continue
        kind = str(conn.get("kind") or "open")
        lock = str(conn.get("lock") or "").lower()
        if kind not in _KINDS:
            low = kind.lower()
            for color in _LOCKS:
                if color in low and lock not in _LOCKS:
                    lock = color
            kind = "lift" if "lift" in low else "door"
        item = {"a": a, "b": b, "kind": kind}
        if lock in _LOCKS:
            item["lock"] = lock
        width = _as_int(conn.get("width"))
        if width is not None and width >= 32:
            item["width"] = width
        connections.append(item)
    out["connections"] = connections
    things: list[dict[str, Any]] = []
    for thing in out.get("things") or []:
        if not isinstance(thing, dict):
            continue
        raw = str(thing.get("type") or "")
        kind = raw if raw in _THING_TYPES else _THING_ALIAS.get(raw.lower().replace(" ", "").replace("_", ""))
        x, y = _as_int(thing.get("x")), _as_int(thing.get("y"))
        if not kind or x is None or y is None:
            continue
        item = {"type": kind, "x": x, "y": y}
        angle = _as_int(thing.get("angle"))
        if angle is not None:
            item["angle"] = angle
        things.append(item)
    out["things"] = things
    objective = out.get("objective_room")
    if isinstance(objective, dict):
        objective = objective.get("id")
    if objective in ids:
        out["objective_room"] = str(objective)
    else:
        out.pop("objective_room", None)
    props: list[dict[str, Any]] = []
    for prop in out.get("props") or []:
        if not isinstance(prop, dict) or prop.get("type") not in {"cover_block", "pillar"}:
            continue
        x, y = _as_int(prop.get("x")), _as_int(prop.get("y"))
        w, h = _as_int(prop.get("w")), _as_int(prop.get("h"))
        if None in (x, y, w, h) or w < 16 or h < 16:
            continue
        item = {"type": prop["type"], "x": x, "y": y, "w": w, "h": h}
        if prop.get("in_room") in ids:
            item["in_room"] = prop["in_room"]
        props.append(item)
    if props:
        out["props"] = props
    else:
        out.pop("props", None)
    return out


def _close_json(text: str) -> str:
    """Append the closers a truncated sample never got to emit."""
    stack: list[str] = []
    in_str = False
    escape = False
    for ch in text:
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]" and stack and stack[-1] == ch:
            stack.pop()
    if in_str:
        text += '"'
    closed = text + "".join(reversed(stack))
    return re.sub(r",(\s*[}\]])", r"\1", closed)


def parse_json_object(text: str) -> dict[str, Any]:
    raw = text.strip()
    if "</think>" in raw:
        raw = raw.split("</think>", 1)[1].strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        fence = raw.rfind("```")
        if fence >= 0:
            raw = raw[:fence]
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        if start < 0:
            raise
        chunk = raw[start:]
        try:
            value, _end = json.JSONDecoder().raw_decode(chunk)
        except json.JSONDecodeError:
            value = json.loads(_close_json(chunk))
    if not isinstance(value, dict):
        raise ValueError("teacher output is not an object")
    return value


def _chat_body(brief: str, model: str) -> dict[str, Any]:
    return {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.7, "num_predict": 800, "num_ctx": 4096},
        "messages": [
            {"role": "system", "content": TEACHER_SYSTEM},
            {"role": "user", "content": brief},
        ],
    }


def ollama_layout_ssh(
    brief: str,
    *,
    model: str,
    timeout: float = 180,
    ssh_host: str = "william",
) -> dict[str, Any]:
    """Call Ollama on william over SSH so a local port forward is not required."""
    proc = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            ssh_host,
            "curl",
            "-sS",
            "-H",
            "Content-Type: application/json",
            "-d",
            "@-",
            "http://127.0.0.1:11434/api/chat",
        ],
        input=json.dumps(_chat_body(brief, model)).encode("utf-8"),
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).decode("utf-8", "replace")[:240])
    payload = json.loads(proc.stdout.decode("utf-8"))
    content = (payload.get("message") or {}).get("content") or ""
    return parse_json_object(content)


def ollama_layout(
    brief: str,
    *,
    host: str,
    model: str,
    timeout: float = 180,
) -> dict[str, Any]:
    body = _chat_body(brief, model)
    req = urllib.request.Request(
        host.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    content = (payload.get("message") or {}).get("content") or ""
    return parse_json_object(content)
