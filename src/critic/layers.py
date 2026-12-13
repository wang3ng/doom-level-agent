"""Layered map metrics: playable, trajectory, design, headline.

One report per map (``data/scores/<name>.metrics.json``).

| Layer | Scale |
| --- | --- |
| playable | hull gate, zero issues → 0 or 5 |
| trajectory | pass rate over the checks below → 0–5 |
| design | five-pillar rubric, heuristic caps kept → 0–5 |
| headline | 0 if not playable, else 0.65·trajectory + 0.35·design |

Trajectory checks read layout JSON only. Each failure carries a code, a room
id when one applies, and a fix class so a later repair loop can consume it.
The headline's design term is the six-band structural score from `critic.bands`.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from pipeline.hull_gate import _solid_props
from udmf.writer import (
    _point_in_room,
    _room_bounds,
    materialize_corridors,
    materialize_shapes,
)

TRAJECTORY_WEIGHT = 0.65
DESIGN_WEIGHT = 0.35
# A player width off the walk axis. Peek cover beside the lane passes;
# a solid on the axis fails. The hull gate still rejects props that block the portal.
LANDMARK_CLEARANCE = 32
PORTAL_ALONG_PAD = 96
STEP_MAX = 24

KEY_TYPES = {"BlueCard": "blue", "YellowCard": "yellow", "RedCard": "red"}
WEAPON_TYPES = {"Shotgun"}
WEAK_ENEMIES = {"Zombieman"}

CHECKS = (
    "path_reaches_exit",
    "key_before_lock",
    "weapon_before_peak",
    "early_combat_cap",
    "lift_or_step_ok",
    "hub_return",
    "landmark_clearance",
)


def _result(
    name: str,
    passed: bool,
    code: str,
    detail: str,
    *,
    room: str | None = None,
    fix: str | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": name,
        "pass": passed,
        "code": code if passed else code,
        "detail": detail,
        "layer": "trajectory",
    }
    if room:
        out["room"] = room
    if not passed and fix:
        out["fix"] = fix
    if passed:
        out["code"] = "OK"
    return out


def normalize_hull_fault(issue: dict[str, Any]) -> dict[str, Any]:
    """Turn a hull audit issue dict into the repair-loop fault packet."""
    from pipeline.hull_gate import HULL_FIX_BY_CODE

    code = str(issue.get("code") or "HULL")
    fault: dict[str, Any] = {
        "layer": "playable",
        "code": code,
        "detail": str(issue.get("message") or issue.get("detail") or code),
        "fix": issue.get("fix") or HULL_FIX_BY_CODE.get(code),
    }
    room = issue.get("room")
    if room:
        fault["room"] = room
    name = issue.get("name")
    if name:
        fault["name"] = name
    return fault


_BAND_FIX = {
    "breadcrumbs": "improve_breadcrumbs",
    "intensity_curve": "fix_intensity_curve",
    "choke_points_and_arenas": "clarify_choke_arena",
    "symmetry_vs_asymmetry": "vary_symmetry",
    "introduction": "strengthen_introduction",
    "escalation": "improve_escalation",
}


def repair_faults(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    """Ordered faults for one repair round.

    Playable 0 → all normalized hull issues.
    Else first failing trajectory check in CHECKS order.
    Else (R5) lowest design band scoring below 2.
    """
    playable = metrics.get("playable") or {}
    if not playable.get("ok"):
        return [normalize_hull_fault(issue) for issue in (playable.get("issues") or [])]

    traj = metrics.get("trajectory") or {}
    checks = traj.get("checks") or {}
    for name in CHECKS:
        check = checks.get(name) or {}
        if check.get("pass"):
            continue
        fault: dict[str, Any] = {
            "layer": "trajectory",
            "name": name,
            "code": check.get("code") or name,
            "detail": check.get("detail") or name,
        }
        if check.get("room"):
            fault["room"] = check["room"]
        if check.get("fix"):
            fault["fix"] = check["fix"]
        return [fault]

    # Trajectory clear → design bands (R5)
    bands = ((metrics.get("design") or {}).get("bands") or {})
    weak: list[tuple[str, int]] = []
    for name, value in bands.items():
        try:
            score = int(value)
        except (TypeError, ValueError):
            continue
        if score < 2:
            weak.append((name, score))
    if not weak:
        return []
    weak.sort(key=lambda item: (item[1], item[0]))
    band_name, score = weak[0]
    return [
        {
            "layer": "design",
            "name": band_name,
            "code": f"BAND_{band_name.upper()}",
            "detail": f"design band {band_name}={score} (want 2)",
            "fix": _BAND_FIX.get(band_name, f"improve_{band_name}"),
        }
    ]


def _rooms(layout: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in layout.get("rooms", []) if r.get("id")}


def _roles(layout: dict[str, Any]) -> dict[str, str]:
    roles: dict[str, str] = {}
    for part in layout.get("part_designs") or []:
        if part.get("id") and part.get("role"):
            roles[str(part["id"])] = str(part["role"])
    for room in layout.get("rooms", []):
        if room.get("role"):
            roles[str(room["id"])] = str(room["role"])
    return roles


def _adjacency(layout: dict[str, Any], rooms: dict[str, dict[str, Any]]):
    adj: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for conn in layout.get("connections", []):
        a, b = conn.get("a"), conn.get("b")
        if a in rooms and b in rooms and a != b:
            adj[a].append((b, conn))
            adj[b].append((a, conn))
    return adj


def _start_room(layout: dict[str, Any], rooms: dict[str, dict[str, Any]], where: dict[int, str]) -> str | None:
    for i, thing in enumerate(layout.get("things", [])):
        if thing.get("type") == "Player1Start" and where.get(i):
            return where[i]
    for thing in layout.get("things", []):
        if thing.get("type") != "Player1Start":
            continue
        for rid, room in rooms.items():
            if _point_in_room(int(thing["x"]), int(thing["y"]), room):
                return rid
    return next(iter(rooms), None)


def _thing_sites(layout: dict[str, Any]) -> dict[int, str | None]:
    """Map thing index → room id, including synthetic corridor sectors."""
    rooms = list(layout.get("rooms", []))
    expanded = materialize_corridors(materialize_shapes(layout))
    synthetic = [r for r in expanded["rooms"] if r.get("_synthetic")]
    sites: dict[int, str | None] = {}
    for i, thing in enumerate(layout.get("things", [])):
        x, y = int(thing["x"]), int(thing["y"])
        hit = None
        for room in rooms:
            if _point_in_room(x, y, room):
                hit = room["id"]
                break
        if hit is None:
            for room in synthetic:
                if _point_in_room(x, y, room):
                    hit = room["id"]
                    break
        sites[i] = hit
    return sites


def _corridor_ends(layout: dict[str, Any]) -> dict[str, tuple[str, str]]:
    ends: dict[str, tuple[str, str]] = {}
    for i, conn in enumerate(layout.get("connections", [])):
        a, b = conn.get("a"), conn.get("b")
        if a and b:
            ends[f"corr_{a}_{b}_{i}"] = (a, b)
    return ends


def _keys_by_room(layout: dict[str, Any], sites: dict[int, str | None]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = defaultdict(set)
    for i, thing in enumerate(layout.get("things", [])):
        color = KEY_TYPES.get(thing.get("type"))
        rid = sites.get(i)
        if color and rid and not str(rid).startswith("corr_"):
            found[rid].add(color)
    return found


def _bfs(
    layout: dict[str, Any],
    *,
    start: str | None = None,
    blocked_locks: set[str] | None = None,
    avoid: set[str] | None = None,
    origin: str | None = None,
) -> list[str]:
    """Key-aware room BFS.

    ``blocked_locks`` never open. ``avoid`` rooms are not entered.
    ``origin`` overrides the player start (used for hub-return probes).
    """
    rooms = _rooms(layout)
    if not rooms:
        return []
    sites = _thing_sites(layout)
    keys_in = _keys_by_room(layout, sites)
    if origin is not None:
        start_id = origin
    else:
        start_id = start or _start_room(layout, rooms, sites)
    if start_id is None or start_id not in rooms:
        return []
    avoid = avoid or set()
    if start_id in avoid:
        return []
    blocked = blocked_locks or set()
    adj = _adjacency(layout, rooms)
    held = frozenset(keys_in.get(start_id, ()))
    queue: deque[tuple[str, frozenset[str]]] = deque([(start_id, held)])
    seen = {(start_id, held)}
    order: list[str] = []
    visited: set[str] = set()
    while queue:
        room_id, keys = queue.popleft()
        if room_id not in visited:
            visited.add(room_id)
            order.append(room_id)
        for nxt, conn in adj[room_id]:
            if nxt in avoid:
                continue
            lock = conn.get("lock")
            if lock and (lock in blocked or lock not in keys):
                continue
            nxt_keys = keys | frozenset(keys_in.get(nxt, ()))
            state = (nxt, nxt_keys)
            if state in seen:
                continue
            seen.add(state)
            queue.append(state)
    return order


def _peak_rooms(layout: dict[str, Any]) -> set[str]:
    roles = _roles(layout)
    peaks = {rid for rid, role in roles.items() if role == "arena"}
    if peaks:
        return peaks
    for room in layout.get("rooms", []):
        rid = str(room.get("id", ""))
        if rid == "arena" or rid.endswith("_arena") or "arena" in rid:
            peaks.add(rid)
    return peaks


def _hub_rooms(layout: dict[str, Any]) -> set[str]:
    return {rid for rid, role in _roles(layout).items() if role == "hub"}


def _weapon_rooms(layout: dict[str, Any], sites: dict[int, str | None]) -> set[str]:
    found: set[str] = set()
    for i, thing in enumerate(layout.get("things", [])):
        if thing.get("type") in WEAPON_TYPES and sites.get(i):
            rid = sites[i]
            if rid and not str(rid).startswith("corr_"):
                found.add(rid)
    return found


def check_path_reaches_exit(layout: dict[str, Any]) -> dict[str, Any]:
    from path.critical_path import extract_critical_path_from_layout

    name = "path_reaches_exit"
    report = extract_critical_path_from_layout(layout)
    if not report.get("ok"):
        return _result(
            name,
            False,
            "PATH_MISSES_EXIT",
            str(report.get("error") or "critical path does not reach the exit"),
            room=report.get("goal"),
            fix="bind_exit_to_objective",
        )
    path = list(report.get("path_rooms") or [])
    objective = layout.get("objective_room")
    sites = _thing_sites(layout)
    exit_room = None
    for i, thing in enumerate(layout.get("things", [])):
        if thing.get("type") == "ExitSwitch":
            exit_room = sites.get(i)
            break
    if objective:
        if objective not in path:
            return _result(
                name,
                False,
                "PATH_MISSES_EXIT",
                f"critical path {path} misses objective room {objective}",
                room=str(objective),
                fix="bind_exit_to_objective",
            )
        if exit_room and exit_room != objective:
            return _result(
                name,
                False,
                "PATH_MISSES_EXIT",
                f"ExitSwitch is in {exit_room}, objective room is {objective}",
                room=str(exit_room),
                fix="bind_exit_to_objective",
            )
        return _result(name, True, "OK", f"path reaches {objective}")
    if exit_room and exit_room in path and report.get("goal_room") == exit_room:
        return _result(name, True, "OK", f"path reaches exit room {exit_room}")
    return _result(
        name,
        False,
        "PATH_MISSES_EXIT",
        "no objective room on the critical path and no ExitSwitch at the goal",
        room=report.get("goal_room"),
        fix="bind_exit_to_objective",
    )


def check_key_before_lock(layout: dict[str, Any]) -> dict[str, Any]:
    name = "key_before_lock"
    sites = _thing_sites(layout)
    locks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for conn in layout.get("connections", []):
        if conn.get("lock"):
            locks[str(conn["lock"])].append(conn)
    key_rooms: dict[str, list[str]] = defaultdict(list)
    for i, thing in enumerate(layout.get("things", [])):
        color = KEY_TYPES.get(thing.get("type"))
        rid = sites.get(i)
        if color and rid:
            key_rooms[color].append(rid)
    if not locks and not key_rooms:
        return _result(name, True, "OK", "no keys or locks")
    problems: list[str] = []
    room_hit: str | None = None
    for color, conns in sorted(locks.items()):
        reachable = set(_bfs(layout, blocked_locks={color}))
        placed = [rid for rid in key_rooms.get(color, []) if rid]
        if not placed:
            problems.append(f"{color} lock has no {color} key")
            room_hit = room_hit or conns[0].get("a")
            continue
        if not any(rid in reachable for rid in placed):
            problems.append(f"{color} key is behind its lock ({', '.join(placed)})")
            room_hit = room_hit or placed[0]
    if problems:
        missing = any("no " in item and "key" in item for item in problems)
        return _result(
            name,
            False,
            "KEY_MISSING" if missing else "KEY_BEHIND_LOCK",
            "; ".join(problems),
            room=room_hit,
            fix="move_key_before_lock",
        )
    if not locks:
        return _result(name, True, "OK", "keys present, no locks")
    return _result(name, True, "OK", "each key is reachable with its lock closed")


def check_weapon_before_peak(layout: dict[str, Any]) -> dict[str, Any]:
    name = "weapon_before_peak"
    sites = _thing_sites(layout)
    weapons = _weapon_rooms(layout, sites)
    peaks = _peak_rooms(layout)
    if not weapons:
        return _result(
            name,
            False,
            "WEAPON_MISSING",
            "no weapon before the peak",
            room=next(iter(peaks), None),
            fix="add_weapon",
        )
    if not peaks:
        return _result(name, True, "OK", "no arena/peak room")
    reachable = set(_bfs(layout, avoid=peaks))
    if weapons & reachable:
        return _result(name, True, "OK", "weapon is reachable without entering the peak")
    return _result(
        name,
        False,
        "WEAPON_AFTER_PEAK",
        f"weapon rooms {sorted(weapons)} are not reachable before peak {sorted(peaks)}",
        room=sorted(weapons)[0],
        fix="place_weapon_before_peak",
    )


def check_early_combat_cap(layout: dict[str, Any]) -> dict[str, Any]:
    name = "early_combat_cap"
    sites = _thing_sites(layout)
    weapons = _weapon_rooms(layout, sites)
    if not weapons:
        return _result(
            name,
            False,
            "WEAPON_MISSING",
            "no weapon to cap early combat against",
            fix="add_weapon",
        )
    optional = {rid for rid, role in _roles(layout).items() if role in {"optional", "secret"}}
    pre = set(_bfs(layout, avoid=weapons | optional))
    ends = _corridor_ends(layout)
    weak = 0
    where: list[str] = []
    for i, thing in enumerate(layout.get("things", [])):
        if thing.get("type") not in WEAK_ENEMIES:
            continue
        rid = sites.get(i)
        if rid in weapons or rid is None or rid in optional:
            continue
        early = rid in pre
        if not early and rid in ends:
            a, b = ends[rid]
            # A corridor into an optional wing is skippable, same as the wing.
            if a in optional or b in optional:
                early = False
            else:
                early = a in pre or b in pre
        if early:
            weak += 1
            where.append(rid or "?")
    for closet in layout.get("closets") or []:
        attach = closet.get("attach_room")
        if attach not in pre:
            continue
        for monster in closet.get("monsters") or []:
            if monster.get("type") in WEAK_ENEMIES:
                weak += 1
                where.append(str(attach))
    if weak <= 1:
        return _result(name, True, "OK", f"{weak} weak enemy before the first weapon")
    return _result(
        name,
        False,
        "EARLY_COMBAT",
        f"{weak} weak enemies before the first weapon ({', '.join(where)})",
        room=where[0] if where and where[0] != "?" else None,
        fix="reduce_early_trash",
    )


def check_lift_or_step_ok(layout: dict[str, Any]) -> dict[str, Any]:
    name = "lift_or_step_ok"
    rooms = _rooms(layout)
    problems: list[str] = []
    room_hit: str | None = None
    for conn in layout.get("connections", []):
        a, b = rooms.get(conn.get("a")), rooms.get(conn.get("b"))
        if not a or not b:
            continue
        delta = abs(int(a.get("floor_height", 0)) - int(b.get("floor_height", 0)))
        kind = conn.get("kind") or "open"
        if delta > STEP_MAX and kind != "lift":
            problems.append(
                f"{conn.get('a')}→{conn.get('b')} floor delta {delta} > {STEP_MAX} uses kind={kind}"
            )
            room_hit = room_hit or conn.get("a")
    if problems:
        return _result(
            name,
            False,
            "STEP_TOO_TALL",
            "; ".join(problems),
            room=room_hit,
            fix="use_lift",
        )
    return _result(name, True, "OK", f"floor steps over {STEP_MAX} use kind=lift")


def check_hub_return(layout: dict[str, Any]) -> dict[str, Any]:
    name = "hub_return"
    locks = [c for c in layout.get("connections", []) if c.get("lock")]
    if not locks:
        return _result(name, True, "OK", "no locked gate")
    hubs = _hub_rooms(layout)
    if not hubs:
        return _result(
            name,
            False,
            "HUB_MISSING",
            "locked gate has no hub to return through",
            room=locks[0].get("a"),
            fix="add_hub",
        )
    sites = _thing_sites(layout)
    key_rooms: dict[str, list[str]] = defaultdict(list)
    for i, thing in enumerate(layout.get("things", [])):
        color = KEY_TYPES.get(thing.get("type"))
        rid = sites.get(i)
        if color and rid and not str(rid).startswith("corr_"):
            key_rooms[color].append(rid)
    problems: list[str] = []
    room_hit: str | None = None
    for conn in locks:
        color = str(conn["lock"])
        reachable = set(_bfs(layout, blocked_locks={color}))
        placed = key_rooms.get(color) or []
        if not placed or not any(rid in reachable for rid in placed):
            problems.append(f"{color} key is not in hand before the gate")
            room_hit = room_hit or (placed[0] if placed else conn.get("a"))
            continue
        a_in, b_in = conn["a"] in reachable, conn["b"] in reachable
        if a_in and not b_in:
            near = conn["a"]
        elif b_in and not a_in:
            near = conn["b"]
        else:
            problems.append(f"{color} gate {conn['a']}-{conn['b']} has no single near side")
            room_hit = room_hit or conn.get("a")
            continue
        for key_room in placed:
            if key_room not in reachable:
                continue
            if key_room in hubs or near in hubs:
                if near not in set(_bfs(layout, blocked_locks={color}, origin=key_room)):
                    problems.append(f"{color} key in {key_room} cannot return to gate {near}")
                    room_hit = room_hit or key_room
                continue
            skipped = set(_bfs(layout, blocked_locks={color}, avoid=hubs, origin=key_room))
            if near in skipped:
                problems.append(
                    f"{color} key in {key_room} reaches gate {near} without the hub"
                )
                room_hit = room_hit or key_room
    if problems:
        return _result(
            name,
            False,
            "HUB_SKIPPED",
            "; ".join(problems),
            room=room_hit,
            fix="route_key_through_hub",
        )
    return _result(name, True, "OK", "key detour returns through the hub before the gate")


def _portal_midlines(layout: dict[str, Any]) -> list[dict[str, Any]]:
    expanded = materialize_corridors(materialize_shapes(layout))
    lines: list[dict[str, Any]] = []
    for room in expanded["rooms"]:
        if not room.get("_synthetic"):
            continue
        x0, y0, x1, y1 = _room_bounds(room)
        if room.get("_portal_left") is not None or room.get("_portal_right") is not None:
            lines.append(
                {
                    "id": room["id"],
                    "axis": "h",
                    "cross": (y0 + y1) / 2.0,
                    "along0": x0,
                    "along1": x1,
                }
            )
        elif room.get("_portal_bottom") is not None or room.get("_portal_top") is not None:
            lines.append(
                {
                    "id": room["id"],
                    "axis": "v",
                    "cross": (x0 + x1) / 2.0,
                    "along0": y0,
                    "along1": y1,
                }
            )
    return lines


def _perp_clearance(prop: dict[str, Any], line: dict[str, Any]) -> float | None:
    """Perpendicular distance from a solid prop to a portal midline.

    None when the prop does not sit in that portal's approach window.
    """
    px0, py0 = int(prop["x"]), int(prop["y"])
    px1, py1 = px0 + int(prop["w"]), py0 + int(prop["h"])
    if line["axis"] == "h":
        along0, along1 = px0, px1
        seg0 = line["along0"] - PORTAL_ALONG_PAD
        seg1 = line["along1"] + PORTAL_ALONG_PAD
        if along1 < seg0 or along0 > seg1:
            return None
        cross = line["cross"]
        if py0 <= cross <= py1:
            return 0.0
        return float(min(abs(py0 - cross), abs(py1 - cross)))
    along0, along1 = py0, py1
    seg0 = line["along0"] - PORTAL_ALONG_PAD
    seg1 = line["along1"] + PORTAL_ALONG_PAD
    if along1 < seg0 or along0 > seg1:
        return None
    cross = line["cross"]
    if px0 <= cross <= px1:
        return 0.0
    return float(min(abs(px0 - cross), abs(px1 - cross)))


def check_landmark_clearance(layout: dict[str, Any]) -> dict[str, Any]:
    name = "landmark_clearance"
    solids = _solid_props(layout)
    if not solids:
        return _result(name, True, "OK", "no solid props")
    lines = _portal_midlines(layout)
    if not lines:
        return _result(name, True, "OK", "no portals")
    worst: tuple[float, dict[str, Any], dict[str, Any]] | None = None
    for prop in solids:
        for line in lines:
            dist = _perp_clearance(prop, line)
            if dist is None or dist >= LANDMARK_CLEARANCE:
                continue
            if worst is None or dist < worst[0]:
                worst = (dist, prop, line)
    if worst is None:
        return _result(
            name,
            True,
            "OK",
            f"solid props are ≥{LANDMARK_CLEARANCE}u from portal midlines",
        )
    dist, prop, line = worst
    return _result(
        name,
        False,
        "LANDMARK_ON_MIDLINE",
        (
            f"{prop.get('type')}@{prop.get('x')},{prop.get('y')} is {dist:.0f}u "
            f"from {line['id']} midline (need ≥{LANDMARK_CLEARANCE})"
        ),
        room=prop.get("in_room"),
        fix="shift_prop_off_portal",
    )


_CHECK_FNS = (
    check_path_reaches_exit,
    check_key_before_lock,
    check_weapon_before_peak,
    check_early_combat_cap,
    check_lift_or_step_ok,
    check_hub_return,
    check_landmark_clearance,
)


def trajectory_report(layout: dict[str, Any]) -> dict[str, Any]:
    checks = [fn(layout) for fn in _CHECK_FNS]
    n_pass = sum(1 for c in checks if c["pass"])
    n = len(checks)
    score = round(5.0 * n_pass / n, 3) if n else 0.0
    return {
        "score": score,
        "n_pass": n_pass,
        "n_checks": n,
        "checks": {c["name"]: {k: v for k, v in c.items() if k != "name"} for c in checks},
    }


def layered_metrics(
    layout: dict[str, Any],
    *,
    design_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Playable / trajectory / design / headline for one layout."""
    if design_report is None:
        from critic.scorer import score_layout

        design_report = score_layout(layout)
    hull = design_report.get("hull_audit") or {}
    playable_ok = bool(hull.get("ok"))
    summary = design_report.get("summary") or {}
    from critic.bands import design_bands

    bands = design_bands(layout)
    design_score = bands["score"]
    rubric = summary.get("rubric_overall")
    if rubric is None and playable_ok:
        rubric = summary.get("overall")
    traj = trajectory_report(layout)
    if playable_ok and design_score is not None:
        headline = round(TRAJECTORY_WEIGHT * traj["score"] + DESIGN_WEIGHT * design_score, 3)
    else:
        headline = 0.0
    return {
        "layout_name": layout.get("name"),
        "playable": {
            "score": 5 if playable_ok else 0,
            "ok": playable_ok,
            "n_issues": int(hull.get("n_issues") or 0),
            "issues": hull.get("issues") or [],
        },
        "trajectory": traj,
        "design": {
            "score": design_score,
            "bands": bands["bands"],
            "rubric_score": None if rubric is None else round(float(rubric), 3),
            "calibration": "bands-v1",
        },
        "headline": headline,
        "weights": {"trajectory": TRAJECTORY_WEIGHT, "design": DESIGN_WEIGHT},
    }


def format_metrics(report: dict[str, Any]) -> str:
    design = report.get("design") or {}
    playable = report.get("playable") or {}
    traj = report.get("trajectory") or {}
    design_score = design.get("score")
    design_txt = "n/a" if design_score is None else f"{design_score}/5"
    lines = [
        f"Headline: {report.get('headline')}/5",
        f"Playable: {playable.get('score')}/5 ({'PASS' if playable.get('ok') else 'FAIL'})",
        (
            f"Trajectory: {traj.get('score')}/5 "
            f"({traj.get('n_pass')}/{traj.get('n_checks')})"
        ),
        f"Design: {design_txt} ({design.get('calibration', '')})",
        "",
    ]
    band_map = design.get("bands") or {}
    if band_map:
        lines.append(
            "Design bands: " + ", ".join(f"{name} {value}" for name, value in band_map.items())
        )
        lines.append("")
    for name, check in (traj.get("checks") or {}).items():
        flag = "PASS" if check.get("pass") else "FAIL"
        extra = ""
        if not check.get("pass") and check.get("code"):
            extra = f" [{check['code']}]"
        lines.append(f"  {flag} {name}{extra}: {check.get('detail', '')}")
    if not playable.get("ok"):
        lines.append("")
        lines.append("Hull issues:")
        for issue in (playable.get("issues") or [])[:8]:
            lines.append(f"  - {issue.get('code')}: {issue.get('message')}")
    return "\n".join(lines)
