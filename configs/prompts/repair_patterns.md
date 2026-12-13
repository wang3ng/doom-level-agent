# Fix-class failure → edit patterns

## use_lift
Failure: floor delta between two rooms >24 with connection kind corridor/door/open.
Edit: set that connection `"kind": "lift"` (keep endpoints). Do not invent new rooms.

## shift_prop_off_portal
Failure: cover_block/pillar sits on portal midline or approach axis.
Edit: nudge the prop perpendicular to the portal until ≥32u clear; keep `in_room` and stay inside room bounds.

## move_key_before_lock
Failure: YellowCard/BlueCard/RedCard is only reachable by crossing its locked door.
Edit: move the matching card into a room on the unlocked side (key wing / hub), not into the locked arena.

## route_key_through_hub
Failure: key path skips the hub before the locked gate.
Edit: ensure connectivity key_room → hub → locked door; do not attach the key room only behind the lock.

## place_weapon_before_peak / add_weapon
Failure: Shotgun missing or only inside the arena/peak.
Edit: place one Shotgun in a pre-peak room on the critical path (teach/hub), not in the peak.

## reduce_early_trash
Failure: more than one Zombieman before the first weapon.
Edit: remove excess early Zombiemen or move them past the weapon pickup.

## bind_exit_to_objective
Failure: no path to ExitSwitch / objective_room.
Edit: put ExitSwitch in objective_room and keep a connected route from Player1Start.

## add_hub
Failure: locked gate with no hub role room.
Edit: mark an intermediate room `role: hub` on the return path, or insert a hub between key and lock without breaking hull gaps.

## improve_breadcrumbs
Failure: design band breadcrumbs < 2 (pickups missing or not spread).
Edit: place HealthBonus/Clip/ArmorBonus in at least two rooms along the path, mid-path preferred.

## fix_intensity_curve
Failure: intensity_curve band < 2 (fight peaks too early or flat).
Edit: keep start clear of trash; put the densest monsters in the peak/arena room.

## clarify_choke_arena
Failure: choke_points_and_arenas band < 2.
Edit: give a narrow choke before a wider arena; name roles choke/arena.

## vary_symmetry
Failure: symmetry_vs_asymmetry band < 2 (too boxy/identical).
Edit: vary room sizes, one L-room or offset wing, different wall textures.

## strengthen_introduction
Failure: introduction band < 2.
Edit: bright start (≥220 light), shotgun in start/teach, calm first room.

## improve_escalation
Failure: escalation band < 2.
Edit: weak trash early, stronger/more monsters only after the weapon and into the peak.
