"""Frozen train and holdout briefs. The holdout is never a training target."""

from __future__ import annotations

TRAIN: list[tuple[str, str]] = [
    ("pump_night", "Night coastal pump station: bright locker start with a shotgun, narrow choke, hub with a pillar, yellow key in a side alcove, yellow-locked arena, quiet raised exit bay."),
    ("reactor_service", "Reactor service route: safe start, shotgun before any fight, hub, red key in a side room, red-locked core, lift up into a calm exit."),
    ("brine_annex", "Brine annex: start room, door to a hub, blue key wing, blue-locked arena with one imp, exit switch in the last room."),
    ("cargo_dock", "Cargo dock: crate-room start, shotgun on the floor, hub, yellow card alcove, locked fight room, exit switch on the far wall."),
    ("coolant_loop", "Coolant loop: start, choke, hub, key detour, locked room, then a lift (not a tall step) into the exit."),
    ("slag_foundry", "Slag foundry: open start with a shotgun, hub pillar off the corridor axis, red key alcove, red-locked arena, exit."),
    ("cistern", "Underground cistern: bright start, dark choke, hub, yellow key pocket, locked arena, exit bay."),
    ("vent_stack", "Vent stack: start on the low floor, lift to the hub, key still on the low floor, locked door on the hub floor, exit."),
    ("acid_pit", "Acid processing: safe start with the shotgun, at most one zombie after that room, hub, blue key, exit switch."),
    ("turbine_hall", "Turbine hall: start, hub, side key room, locked gallery, quiet exit with the switch."),
    ("filter_beds", "Filter beds: a line of rooms with a key wing that returns through the middle hub before a locked exit approach."),
    ("pump_west", "West pump wing: locker start, service door, hub, key room, arena behind a lock, exit."),
    ("night_shift", "Night shift: few monsters, shotgun in the start room, yellow lock after the key is collected, exit switch."),
    ("overflow", "Overflow channel: start, choke, hub, key, locked room, lift to the exit."),
    ("manifold", "Pipe manifold: a hub with a key wing, an empty side room, and a locked arena, then the exit."),
    ("sump", "Sump: start in the pit, lift up to the hub, red key, locked approach, exit switch."),
    ("boiler", "Boiler house: tool-room start, shotgun, door, hub, key alcove, imp arena behind the lock, exit switch."),
    ("brine_east", "East brine gallery: start, hub, key, locked arena, exit. No monsters before the shotgun."),
    ("service_pit", "Service pit: start below, lift to the hub, yellow key, locked arena on the hub floor, exit."),
    ("final_bay", "Short station: start with a shotgun, hub, key alcove, locked room that holds the exit switch."),
    ("gantry_walk", "Gantry walk: start on a catwalk with a shotgun, hub, yellow key nook, locked machine hall, quiet exit."),
    ("intake_tower", "Intake tower: bright start, dark shaft choke, hub, blue key, locked fan room, lift to exit."),
]

HOLDOUT: list[tuple[str, str]] = [
    ("hold_quay", "Quay pumphouse: locker start, shotgun, hub, yellow key side room, locked cargo arena, exit switch."),
    ("hold_core", "Core tour: start, shotgun, hub, red key before the locked core, lift to a quiet exit."),
    ("hold_silo", "Converted silo: ground start, lift to a hub, blue key, locked upper room, exit."),
    ("hold_pier", "Pier house: bright start, choke, hub pillar, key alcove, locked fight, exit bay."),
    ("hold_vault", "Vault antechamber: start with a shotgun, hub, yellow key, yellow door, exit switch beyond it."),
    ("hold_kiln", "Kiln: low start, lift to the hub, red key on the low floor, locked kiln, exit."),
    ("hold_drain", "Drain gallery: start, one door, hub, key wing, locked arena, exit. At most one zombie before the gun."),
    ("hold_annex", "North annex: start, hub, key, locked room, step-free exit switch room."),
    ("hold_gantry", "Gantry holdout: start with shotgun, hub pillar, yellow key, locked hall, exit bay."),
    ("hold_intake", "Intake holdout: start, choke, hub, blue key before locked fan room, lift exit."),
]


def frozen_briefs() -> list[dict[str, str]]:
    rows = [{"brief_id": bid, "split": "train", "text": text} for bid, text in TRAIN]
    rows += [{"brief_id": bid, "split": "holdout", "text": text} for bid, text in HOLDOUT]
    return rows


def by_id() -> dict[str, dict[str, str]]:
    return {row["brief_id"]: row for row in frozen_briefs()}
