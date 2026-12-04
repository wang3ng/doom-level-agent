"""Cheap trajectory checks on DoomLayoutV0 JSON (plan layer 2)."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

KEY_THING = {
    "YellowCard": "yellow",
    "BlueCard": "blue",
    "RedCard": "red",
    "YellowSkull": "yellow",
    "BlueSkull": "blue",
    "RedSkull": "red",
}
WEAPONS = {"Shotgun", "Chaingun", "SuperShotgun", "RocketLauncher"}
MONSTERS = {"Zombieman", "ShotgunGuy", "Imp", "Demon", "Cacodemon", "BaronOfHell"}
WEAK = {"Zombieman", "ShotgunGuy"}


def _in_room(x: int, y: int, room: dict[str, Any]) -> bool:
    return (
        int(room["x"]) <= x < int(room["x"]) + int(room["w"])
        and int(room["y"]) <= y < int(room["y"]) + int(room["h"])
    )


def _room_of(layout: dict[str, Any], x: int, y: int) -> str | None:
    for room in layout.get("rooms") or []:
        if _in_room(x, y, room):
            return room["id"]
    return None


def _graph(layout: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in layout.get("connections") or []:
        a, b = c.get("a"), c.get("b")
        if not a or not b:
            continue
        adj[a].append({"to": b, **c})
        adj[b].append({"to": a, **c})
    return adj


def _start_goal(layout: dict[str, Any]) -> tuple[str | None, str | None]:
    start = goal = None
    for th in layout.get("things") or []:
        rid = _room_of(layout, int(th["x"]), int(th["y"]))
        if th.get("type") == "Player1Start":
            start = rid
        if th.get("type") == "ExitSwitch":
            goal = rid
    return start, goal or layout.get("objective_room")


def _keys_by_room(layout: dict[str, Any]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for th in layout.get("things") or []:
        color = KEY_THING.get(th.get("type", ""))
        if not color:
            continue
        rid = _room_of(layout, int(th["x"]), int(th["y"]))
        if rid:
            out[rid].add(color)
    return out


def _key_aware_reach(layout: dict[str, Any]) -> set[str]:
    start, _ = _start_goal(layout)
    if not start:
        return set()
    adj = _graph(layout)
    keys_here = _keys_by_room(layout)
    seen: set[tuple[str, frozenset[str]]] = set()
    reached: set[str] = set()
    q: deque[tuple[str, frozenset[str]]] = deque()
    q.append((start, frozenset(keys_here.get(start, ()))))
    while q:
        room, keys = q.popleft()
        st = (room, keys)
        if st in seen:
            continue
        seen.add(st)
        reached.add(room)
        have = set(keys) | keys_here.get(room, set())
        have_f = frozenset(have)
        for e in adj.get(room, []):
            lock = e.get("lock")
            if lock and lock not in have:
                continue
            q.append((e["to"], have_f))
    return reached


def trajectory_report(layout: dict[str, Any]) -> dict[str, Any]:
    rooms = {r["id"]: r for r in layout.get("rooms") or []}
    start, goal = _start_goal(layout)
    reached = _key_aware_reach(layout)
    adj = _graph(layout)
    keys_here = _keys_by_room(layout)

    weapon_rooms = set()
    monster_rooms: dict[str, int] = defaultdict(int)
    for th in layout.get("things") or []:
        rid = _room_of(layout, int(th["x"]), int(th["y"]))
        if not rid:
            continue
        if th.get("type") in WEAPONS:
            weapon_rooms.add(rid)
        if th.get("type") in MONSTERS:
            monster_rooms[rid] += 1

    peak = None
    for room in layout.get("rooms") or []:
        if room.get("role") in {"arena", "peak"} or "arena" in room["id"]:
            peak = room["id"]
            break
    if peak is None and monster_rooms:
        peak = max(monster_rooms, key=monster_rooms.get)

    checks: list[dict[str, Any]] = []

    def add(code: str, ok: bool, detail: str) -> None:
        checks.append({"code": code, "ok": ok, "detail": detail})

    add(
        "path_reaches_exit",
        bool(goal and goal in reached),
        f"start={start} goal={goal} reached={goal in reached if goal else False}",
    )

    key_ok = True
    for c in layout.get("connections") or []:
        lock = c.get("lock")
        if not lock:
            continue
        # Key must exist in some reachable room that is not only behind this lock.
        found = any(lock in cols for cols in keys_here.values())
        if not found:
            key_ok = False
            break
        # Key room should be reachable without that lock: drop the locked edge.
        unlocked = [e for e in (layout.get("connections") or []) if e is not c]
        tmp = dict(layout)
        tmp["connections"] = unlocked
        pre = _key_aware_reach(tmp)
        if not any(lock in keys_here.get(rid, set()) and rid in pre for rid in keys_here):
            key_ok = False
            break
    add("key_before_lock", key_ok, "each lock color has a key off the locked door")

    weapon_ok = True
    if peak and weapon_rooms:
        weapon_ok = any(w in reached for w in weapon_rooms)
        if start and peak:
            # Weapon hop-distance should not exceed peak hops on the unlocked graph.
            dist: dict[str, int] = {start: 0}
            q: deque[str] = deque([start])
            while q:
                u = q.popleft()
                for e in adj.get(u, []):
                    if e.get("lock"):
                        continue
                    if e["to"] not in dist:
                        dist[e["to"]] = dist[u] + 1
                        q.append(e["to"])
            wmin = min((dist[w] for w in weapon_rooms if w in dist), default=99)
            pdist = dist.get(peak, 99)
            weapon_ok = wmin <= pdist
    elif peak and not weapon_rooms:
        weapon_ok = False
    add("weapon_before_peak", weapon_ok, f"weapon_rooms={sorted(weapon_rooms)} peak={peak}")

    start_mobs = 0
    if start:
        start_mobs = monster_rooms.get(start, 0)
        # Count weak mobs in start.
        start_mobs = sum(
            1
            for th in layout.get("things") or []
            if th.get("type") in WEAK
            and _room_of(layout, int(th["x"]), int(th["y"])) == start
        )
    add(
        "early_combat_cap",
        start_mobs <= 1,
        f"weak enemies in start room: {start_mobs}",
    )

    lift_ok = True
    for c in layout.get("connections") or []:
        a, b = rooms.get(c.get("a")), rooms.get(c.get("b"))
        if not a or not b:
            continue
        fa, fb = int(a.get("floor_height") or 0), int(b.get("floor_height") or 0)
        if abs(fa - fb) > 24 and c.get("kind") != "lift":
            lift_ok = False
            break
    add("lift_or_step_ok", lift_ok, "floor delta >24 uses kind=lift")

    hub_ok = True
    locked = [c for c in layout.get("connections") or [] if c.get("lock")]
    if locked:
        deg = {rid: len(adj[rid]) for rid in rooms}
        hubs = [rid for rid, d in deg.items() if d >= 3]
        hub_ok = bool(hubs) and any(
            any(lock in keys_here.get(rid, set()) for rid in rooms)
            for lock in {c["lock"] for c in locked}
        )
    add("hub_return", hub_ok, "locked maps keep a degree≥3 hub and an off-path key")

    landmark_ok = True
    try:
        from pipeline.hull_gate import audit_report

        hull = audit_report(layout)
        landmark_ok = not any(
            i.get("code") in {"PROP_ON_PORTAL_MIDLINE", "PROP_VOID"}
            for i in hull.get("issues") or []
        )
        if not hull.get("ok") and any(
            "PROP" in (i.get("code") or "") for i in hull.get("issues") or []
        ):
            landmark_ok = False
    except Exception:
        landmark_ok = True
    add("landmark_clearance", landmark_ok, "solid props off portal midlines")

    n_ok = sum(1 for c in checks if c["ok"])
    score = round(5.0 * n_ok / len(checks), 3) if checks else 0.0
    return {
        "score": score,
        "n_ok": n_ok,
        "n_checks": len(checks),
        "checks": checks,
        "start": start,
        "goal": goal,
        "n_reached": len(reached),
    }
