"""Frozen brief list. The last eight ids are the holdout split."""

from __future__ import annotations

HOLDOUT_IDS = {
    "h01",
    "h02",
    "h03",
    "h04",
    "h05",
    "h06",
    "h07",
    "h08",
}

BRIEFS: list[dict[str, str]] = [
    {"id": "t01", "theme": "brine pump", "text": "Coastal brine pump station. Bright locker, dark choke, hub return, yellow key alcove, arena, calm exit."},
    {"id": "t02", "theme": "nuclear plant", "text": "Phobos tech plant. Bright start hall, L hub, lift to the shotgun, red key, nukage walk, arena, computer exit."},
    {"id": "t03", "theme": "cargo dock", "text": "Night cargo dock. Teach room with a shotgun, crate choke, hub, blue key shed, locked warehouse arena, quiet exit."},
    {"id": "t04", "theme": "ice bunker", "text": "Ice bunker. Cold bright start, narrow ice choke, round hub, yellow key pit, locked arena, tight exit."},
    {"id": "t05", "theme": "sewer plant", "text": "Sewer plant. Dry start, slimy choke, pump hub, red key alcove, flooded arena, raised exit."},
    {"id": "t06", "theme": "star fort", "text": "Star fort. Gatehouse start, corridor choke, courtyard hub, blue key chapel, locked yard arena, keep exit."},
    {"id": "t07", "theme": "ore silo", "text": "Ore silo. Lift lobby start, conveyor choke, silo hub, yellow key booth, locked pit arena, catwalk exit."},
    {"id": "t08", "theme": "ash temple", "text": "Ash temple. Torch start, pillared choke, nave hub, red key shrine, locked crypt arena, dawn exit."},
    {"id": "t09", "theme": "rail yard", "text": "Rail yard. Office start, track choke, roundhouse hub, blue key tower, locked shed arena, signal exit."},
    {"id": "t10", "theme": "bio lab", "text": "Bio lab. Clean start, airlock choke, lab hub, yellow key fridge, locked kennel arena, decon exit."},
    {"id": "t11", "theme": "lava foundry", "text": "Lava foundry. Cool start, grill choke, crucible hub, red key cage, locked pour arena, slag exit."},
    {"id": "t12", "theme": "moon hangar", "text": "Moon hangar. Airlock start, gantry choke, bay hub, blue key locker, locked pad arena, cockpit exit."},
    {"id": "t13", "theme": "flooded mall", "text": "Flooded mall. Dry lobby start, store choke, atrium hub, yellow key kiosk, locked court arena, roof exit."},
    {"id": "t14", "theme": "cliff fort", "text": "Cliff fort. Gate start, stair choke, bailey hub, red key tower, locked wall arena, postern exit."},
    {"id": "t15", "theme": "crystal mine", "text": "Crystal mine. Lamp start, seam choke, shaft hub, blue key cage, locked geode arena, lift exit."},
    {"id": "t16", "theme": "radio bunker", "text": "Radio bunker. Static-free start, duct choke, console hub, yellow key booth, locked dish arena, antenna exit."},
    {"id": "t17", "theme": "vine greenhouse", "text": "Vine greenhouse. Potting start, mist choke, glass hub, red key shed, locked grove arena, gate exit."},
    {"id": "t18", "theme": "subway works", "text": "Subway works. Platform start, tunnel choke, junction hub, blue key booth, locked siding arena, stair exit."},
    {"id": "t19", "theme": "sand refinery", "text": "Sand refinery. Shade start, pipe choke, tank hub, yellow key shack, locked pit arena, dune exit."},
    {"id": "t20", "theme": "obsidian keep", "text": "Obsidian keep. Torch start, hall choke, throne hub, red key vault, locked court arena, gate exit."},
    {"id": "h01", "theme": "coral station", "text": "Coral station holdout. Bright dock, dark pipe, hub return, yellow key, arena, calm exit."},
    {"id": "h02", "theme": "cobalt reactor", "text": "Cobalt reactor holdout. Bright hall, L hub, shotgun lift, red key, hazard walk, arena, exit."},
    {"id": "h03", "theme": "paper mill", "text": "Paper mill holdout. Dry start, roller choke, hub, blue key office, locked floor arena, loft exit."},
    {"id": "h04", "theme": "glacier dock", "text": "Glacier dock holdout. Warm start, ice choke, hub, yellow key hut, locked hold arena, pier exit."},
    {"id": "h05", "theme": "cinder abbey", "text": "Cinder abbey holdout. Chapel start, cloister choke, hub, red key altar, locked nave arena, yard exit."},
    {"id": "h06", "theme": "tin cannery", "text": "Tin cannery holdout. Office start, belt choke, hub, blue key cage, locked floor arena, dock exit."},
    {"id": "h07", "theme": "marble bath", "text": "Marble bath holdout. Cool start, steam choke, hub, yellow key niche, locked pool arena, stair exit."},
    {"id": "h08", "theme": "rust ship", "text": "Rust ship holdout. Cabin start, gangway choke, hub, red key locker, locked hold arena, bridge exit."},
]


def split_of(brief_id: str) -> str:
    return "holdout" if brief_id in HOLDOUT_IDS else "train"
