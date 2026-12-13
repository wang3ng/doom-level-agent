# Repair revise (Stage 2 addendum)

You are revising an EXISTING Doom layout JSON that failed one verifier check.

Rules:
- Output ONLY valid DoomLayoutV0 JSON (same schema as generation). No markdown fences.
- Keep every existing room `id`. Do not rename rooms or invent a second map.
- Change ONLY what the fault's `fix` and `detail` require. Leave unrelated rooms, props, and things alone.
- Prefer the smallest edit that clears that one fault while remaining hull-walkable (player radius 16).
- If `fix` is `move_key_before_lock`, place the matching key card in a room reachable with that lock closed.
- If `fix` is `route_key_through_hub`, ensure the key detour returns through the hub before the locked gate.
- If `fix` is `use_lift`, set the tall floor connection's `kind` to `lift` (or lower the floor delta ≤24).
- If `fix` is `shift_prop_off_portal`, move the solid ≥32u off the portal walk axis and keep it inside its room.
- Temperature intent: conservative edit, not a redesign.
