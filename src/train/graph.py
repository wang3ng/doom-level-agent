"""Short room graph. The compiler places coordinates; the grader scores the layout."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

ROLES = {"start", "hub", "key", "arena", "exit", "choke", "optional", "secret", "room"}
KINDS = {"corridor", "door", "open", "lift"}
LOCKS = {"blue", "yellow", "red"}
THINGS = {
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
_KEY_FOR = {"blue": "BlueCard", "yellow": "YellowCard", "red": "RedCard"}
_KIND_ALIAS = {
    "locked": "door",
    "lock": "door",
    "yellow_lock": "door",
    "blue_lock": "door",
    "red_lock": "door",
    "ladder": "lift",
    "stairs": "lift",
    "step": "corridor",
    "hall": "corridor",
    "hallway": "corridor",
}


def _snap(value: Any, minimum: int = 128) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = minimum
    number = max(minimum, number)
    return ((number + 63) // 64) * 64


def coerce_graph(raw: dict[str, Any]) -> dict[str, Any]:
    """Force a teacher or student object onto the graph enums. Unknown tokens are dropped."""
    rooms: list[dict[str, Any]] = []
    seen: set[str] = set()
    for room in raw.get("rooms") or []:
        if not isinstance(room, dict):
            continue
        rid = str(room.get("id") or "").strip()
        if not rid or rid in seen:
            continue
        seen.add(rid)
        role = str(room.get("role") or "room").lower()
        if role not in ROLES:
            role = "room"
        rooms.append(
            {
                "id": rid,
                "role": role,
                "w": _snap(room.get("w")),
                "h": _snap(room.get("h")),
                "floor": int(room.get("floor") or room.get("floor_height") or 0),
            }
        )
    ids = {room["id"] for room in rooms}
    links: list[dict[str, Any]] = []
    for link in raw.get("links") or raw.get("connections") or []:
        if not isinstance(link, dict):
            continue
        a = link.get("a")
        b = link.get("b")
        if isinstance(a, dict):
            a = a.get("id")
        if isinstance(b, dict):
            b = b.get("id")
        a, b = str(a or ""), str(b or "")
        if a not in ids or b not in ids or a == b:
            continue
        kind = str(link.get("kind") or "door").lower()
        lock = str(link.get("lock") or "").lower()
        if lock not in LOCKS:
            for color in LOCKS:
                if color in kind:
                    lock = color
                    break
            else:
                lock = ""
        kind = _KIND_ALIAS.get(kind, kind)
        if kind not in KINDS:
            kind = "door"
        item: dict[str, Any] = {"a": a, "b": b, "kind": kind}
        if lock in LOCKS:
            item["lock"] = lock
        links.append(item)
    things: list[dict[str, Any]] = []
    for thing in raw.get("things") or []:
        if not isinstance(thing, dict):
            continue
        kind = str(thing.get("type") or "")
        room = thing.get("room") or thing.get("in_room")
        if isinstance(room, dict):
            room = room.get("id")
        room = str(room or "")
        if kind not in THINGS or room not in ids:
            continue
        things.append({"type": kind, "room": room})
    name = raw.get("name")
    graph: dict[str, Any] = {"rooms": rooms, "links": links, "things": things}
    if isinstance(name, str) and name.strip():
        graph["name"] = name.strip()[:64]
    return graph


def layout_to_graph(layout: dict[str, Any]) -> dict[str, Any]:
    """Drop coordinates from a full layout. Things keep the room that contains them."""
    roles: dict[str, str] = {}
    for part in layout.get("part_designs") or []:
        if part.get("id") and part.get("role"):
            roles[str(part["id"])] = str(part["role"])
    rooms = []
    for room in layout.get("rooms") or []:
        if room.get("_synthetic") or not room.get("id"):
            continue
        rid = str(room["id"])
        role = str(room.get("role") or roles.get(rid) or "room").lower()
        rooms.append(
            {
                "id": rid,
                "role": role if role in ROLES else "room",
                "w": _snap(room.get("w")),
                "h": _snap(room.get("h")),
                "floor": int(room.get("floor_height") or 0),
            }
        )
    ids = {room["id"] for room in rooms}
    links = []
    for conn in layout.get("connections") or []:
        a, b = str(conn.get("a") or ""), str(conn.get("b") or "")
        if a not in ids or b not in ids:
            continue
        item: dict[str, Any] = {"a": a, "b": b, "kind": str(conn.get("kind") or "door")}
        if conn.get("lock") in LOCKS:
            item["lock"] = conn["lock"]
        links.append(item)
    things = []
    for thing in layout.get("things") or []:
        if thing.get("type") not in THINGS:
            continue
        x, y = int(thing["x"]), int(thing["y"])
        room_id = None
        for room in layout.get("rooms") or []:
            if room.get("_synthetic"):
                continue
            rx, ry = int(room["x"]), int(room["y"])
            if rx <= x < rx + int(room["w"]) and ry <= y < ry + int(room["h"]):
                room_id = str(room["id"])
                break
        if room_id in ids:
            things.append({"type": thing["type"], "room": room_id})
    return coerce_graph({"name": layout.get("name"), "rooms": rooms, "links": links, "things": things})


def _hits(rect: tuple[int, int, int, int], other: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = rect
    bx, by, bw, bh = other
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def _facing(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    y_overlap = min(ay + ah, by + bh) - max(ay, by)
    x_overlap = min(ax + aw, bx + bw) - max(ax, bx)
    if ax + aw <= bx or bx + bw <= ax:
        gap = (bx - (ax + aw)) if ax + aw <= bx else (ax - (bx + bw))
        return 0 < gap <= 256 and y_overlap >= 64
    if ay + ah <= by or by + bh <= ay:
        gap = (by - (ay + ah)) if ay + ah <= by else (ay - (by + bh))
        return 0 < gap <= 256 and x_overlap >= 64
    return False


def _hub_ids(graph: dict[str, Any]) -> set[str]:
    hubs = {room["id"] for room in graph["rooms"] if room["role"] == "hub"}
    if hubs or not any(link.get("lock") for link in graph["links"]):
        return hubs
    degree: dict[str, int] = defaultdict(int)
    for link in graph["links"]:
        degree[link["a"]] += 1
        degree[link["b"]] += 1
    ranked = sorted(degree, key=lambda rid: degree[rid], reverse=True)
    blocked = {room["id"] for room in graph["rooms"] if room["role"] in {"start", "exit"}}
    chosen = next((rid for rid in ranked if rid not in blocked), None)
    if chosen is None and ranked:
        chosen = ranked[0]
    if chosen is None:
        return set()
    for room in graph["rooms"]:
        if room["id"] == chosen:
            room["role"] = "hub"
    return {chosen}


def _key_ids(graph: dict[str, Any]) -> set[str]:
    found = {room["id"] for room in graph["rooms"] if room["role"] == "key"}
    for thing in graph["things"]:
        if thing["type"] in _KEY_FOR.values():
            found.add(thing["room"])
    return found


def _route_locks_through_hub(graph: dict[str, Any]) -> None:
    """A lock on the key room counts as skipping the hub. Move it onto the hub."""
    hubs = _hub_ids(graph)
    if not hubs:
        return
    hub = next(iter(hubs))
    keys = _key_ids(graph)
    kept: list[dict[str, Any]] = []
    moved: list[tuple[str, str]] = []
    for link in graph["links"]:
        color = link.get("lock")
        if not color or link["a"] in hubs or link["b"] in hubs:
            kept.append(link)
            continue
        if link["a"] not in keys and link["b"] not in keys:
            kept.append(link)
            continue
        other = link["b"] if link["a"] in keys else link["a"]
        moved.append((other, color))
    for other, color in moved:
        target = next((link for link in kept if {link["a"], link["b"]} == {hub, other}), None)
        if target is None:
            target = {"a": hub, "b": other, "kind": "door"}
            kept.append(target)
        target["lock"] = color
        target["kind"] = "door"
    graph["links"] = kept


def _side_rect(parent: tuple[int, int, int, int], spec: dict[str, Any], side: str) -> tuple[int, int, int, int]:
    px, py, pw, ph = parent
    w, h = spec["w"], spec["h"]
    if side == "east":
        return (px + pw + 128, py, w, h)
    if side == "north":
        return (px, py + ph + 128, w, h)
    if side == "south":
        return (px, py - h - 128, w, h)
    return (px - w - 128, py, w, h)


def _faces_forbidden(
    rect: tuple[int, int, int, int],
    room_id: str,
    placed: dict[str, tuple[int, int, int, int]],
    keys: set[str],
    locked: set[str],
) -> bool:
    partners = locked if room_id in keys else keys if room_id in locked else set()
    return any(_facing(rect, placed[other]) for other in partners if other in placed)


def _root(graph: dict[str, Any]) -> str:
    for thing in graph["things"]:
        if thing["type"] == "Player1Start":
            return thing["room"]
    for room in graph["rooms"]:
        if room["role"] == "start":
            return room["id"]
    return graph["rooms"][0]["id"]


def expand_graph(graph: dict[str, Any], *, name: str = "graph_level") -> dict[str, Any]:
    """Pack the graph onto a grid and fill start, shotgun, and exit if the graph omitted them."""
    graph = coerce_graph(graph)
    if not graph["rooms"]:
        raise ValueError("graph has no rooms")
    _route_locks_through_hub(graph)
    by_id = {room["id"]: room for room in graph["rooms"]}
    adj: dict[str, list[str]] = defaultdict(list)
    for link in graph["links"]:
        adj[link["a"]].append(link["b"])
        adj[link["b"]].append(link["a"])
    hubs = {room["id"] for room in graph["rooms"] if room["role"] == "hub"}
    keys = _key_ids(graph)
    locked = {end for link in graph["links"] if link.get("lock") for end in (link["a"], link["b"]) if end not in hubs}
    root = _root(graph)
    placed: dict[str, tuple[int, int, int, int]] = {}
    occupied: list[tuple[int, int, int, int]] = []
    seen = {root}
    first = by_id[root]
    placed[root] = (0, 0, first["w"], first["h"])
    occupied.append(placed[root])
    queue = deque([root])
    while queue:
        cur = queue.popleft()
        px, py, pw, ph = placed[cur]
        for nxt in adj[cur]:
            if nxt in seen or nxt not in by_id:
                continue
            seen.add(nxt)
            spec = by_id[nxt]
            sides = ["east", "north", "south", "west"]
            if cur in hubs and nxt in keys:
                sides = ["north", "west", "south", "east"]
            elif cur in hubs and nxt in locked:
                sides = ["east", "south", "west", "north"]
            candidates = [_side_rect((px, py, pw, ph), spec, side) for side in sides]
            spot = None
            for rect in candidates:
                if any(_hits(rect, other) for other in occupied):
                    continue
                if not _facing(rect, placed[cur]):
                    continue
                if _faces_forbidden(rect, nxt, placed, keys, locked):
                    continue
                spot = rect
                break
            if spot is None:
                x = max(item[0] + item[2] for item in occupied) + 128
                spot = (x, py, spec["w"], spec["h"])
            placed[nxt] = spot
            occupied.append(spot)
            queue.append(nxt)
    for room in graph["rooms"]:
        if room["id"] in placed:
            continue
        spec = room
        x = max(item[0] + item[2] for item in occupied) + 128
        placed[room["id"]] = (x, 0, spec["w"], spec["h"])
        occupied.append(placed[room["id"]])
    dx = max(0, -min(item[0] for item in placed.values()))
    dy = max(0, -min(item[1] for item in placed.values()))
    if dx or dy:
        placed = {rid: (x + dx, y + dy, w, h) for rid, (x, y, w, h) in placed.items()}

    rooms_out = []
    for room in graph["rooms"]:
        x, y, w, h = placed[room["id"]]
        floor = int(room["floor"])
        rooms_out.append(
            {
                "id": room["id"],
                "role": room["role"],
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "floor_height": floor,
                "ceiling_height": floor + 128,
                "light": 220 if room["role"] == "start" else 160,
            }
        )
    floors = {room["id"]: int(room["floor"]) for room in graph["rooms"]}
    connections = []
    for link in graph["links"]:
        if not _facing(placed[link["a"]], placed[link["b"]]):
            continue
        kind = link["kind"]
        if abs(floors[link["a"]] - floors[link["b"]]) > 24:
            kind = "lift"
        item = {"a": link["a"], "b": link["b"], "kind": kind, "width": 64}
        if link.get("lock"):
            item["lock"] = link["lock"]
        connections.append(item)

    counts: dict[str, int] = defaultdict(int)

    def put(room_id: str, kind: str) -> dict[str, Any]:
        x, y, w, h = placed[room_id]
        i = counts[room_id]
        counts[room_id] += 1
        return {
            "type": kind,
            "x": min(x + 48 + (i % 4) * 32, x + w - 16),
            "y": min(y + 48 + (i // 4) * 32, y + h - 16),
            "angle": 0,
        }

    things = [put(thing["room"], thing["type"]) for thing in graph["things"]]
    have = {thing["type"] for thing in things}
    start_room = root if root in placed else rooms_out[0]["id"]
    exit_room = next((room["id"] for room in graph["rooms"] if room["role"] == "exit"), rooms_out[-1]["id"])
    if "Player1Start" not in have:
        things.insert(0, put(start_room, "Player1Start"))
    if "Shotgun" not in have:
        things.append(put(start_room, "Shotgun"))
    if "ExitSwitch" not in have:
        things.append(put(exit_room, "ExitSwitch"))
    keyed = {thing["type"] for thing in graph["things"]}
    for item in connections:
        color = item.get("lock")
        if color and _KEY_FOR[color] not in keyed:
            item.pop("lock", None)
    critical_path = _critical_path_from_graph(graph, exit_room=exit_room, start_room=start_room)
    return {
        "name": str(graph.get("name") or name)[:64],
        "brief": name,
        "objective_room": exit_room,
        "critical_path": critical_path,
        "rooms": rooms_out,
        "connections": connections,
        "things": things,
    }


_PLOT_ORDER = ("start", "teach", "choke", "hub", "key", "lock", "peak", "arena", "exit")


def _critical_path_from_graph(
    graph: dict[str, Any], *, exit_room: str, start_room: str
) -> dict[str, Any]:
    """Fill schema critical_path from graph roles."""
    by_role: dict[str, list[str]] = defaultdict(list)
    for room in graph["rooms"]:
        by_role[str(room.get("role") or "room")].append(room["id"])
    nodes: list[dict[str, str]] = []
    seen: set[str] = set()
    role_map = {
        "start": "start",
        "teach": "teach",
        "choke": "choke",
        "hub": "hub",
        "key": "key",
        "arena": "peak",
        "peak": "peak",
        "exit": "exit",
    }
    for role in _PLOT_ORDER:
        for rid in by_role.get(role, []):
            if rid in seen:
                continue
            nodes.append({"id": rid, "role": role_map.get(role, role)})
            seen.add(rid)
    if start_room not in seen:
        nodes.insert(0, {"id": start_room, "role": "start"})
        seen.add(start_room)
    if exit_room not in seen:
        nodes.append({"id": exit_room, "role": "exit"})
        seen.add(exit_room)
    # Locked connection endpoint that is not the key room → lock node
    for link in graph.get("links") or []:
        if not link.get("lock"):
            continue
        for end in (link.get("a"), link.get("b")):
            if end and end not in seen and end not in by_role.get("key", []):
                nodes.insert(-1 if nodes else 0, {"id": end, "role": "lock"})
                seen.add(end)
                break
    optional = []
    for room in graph["rooms"]:
        role = room.get("role")
        if role in {"optional", "secret"} and room["id"] not in seen:
            attach = start_room
            for link in graph.get("links") or []:
                if link.get("a") == room["id"]:
                    attach = link.get("b") or attach
                elif link.get("b") == room["id"]:
                    attach = link.get("a") or attach
            optional.append({"attach_after": attach, "room": room["id"]})
    return {"nodes": nodes, "optional": optional}
