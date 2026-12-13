# Plan directions

Working plan for doom-level-agent after the brine / nuclear playtests. The thesis: the bottleneck is not prompting, it is the lack of a checkable contract between the generator and the engine. The LLM is a swappable component; the contribution is the representation, the verified compiler, the metrics, and the repair loop.

Priority order: **playable → trajectory → design → diversity**. Do not work on a later layer while an earlier one is unreliable.

---

## 1. Intermediate representation: critical-path graph (Riedl)

Grounding: Riedl's experience management and GAME FORGE treat story as progression through space, encoded as a plot graph (precedence constraints + mutually exclusive branches) laid out as "islands and bridges".

- Add a `critical_path` block to the layout schema: ordered nodes `start → teach → key → lock → peak → exit`, each bound to a room id, plus `optional` branches attached between plot nodes.
- Compiler/validator rule: optional rooms may only attach to plot rooms or corridors between them; they must never sit on the only route between two plot nodes.
- Stage 2 emits the graph first, then geometry that realizes it.
- Supports **RQ1**: does the IR raise the finishable-map rate over flat room/connection JSON with the same model?

## 2. Verified compiler (done, keep extending)

Current gate (`src/pipeline/hull_gate.py`, `scripts/hull_audit.py`), enforced in `stage3_build.build_map`:

- room / closet overlap
- hollow props (`PROP_VOID`), props on portal midlines or approach axes
- incomplete door **and** lift openings, half-portal on short L-wing faces
- corridor clearance ≥ 32
- r=16 walkability BFS from spawn to ExitSwitch

Next:

- Key-aware BFS: treat locked doors as closed until the matching key cell is visited.
- Lift traversal check: rideable in both directions, not just walkable at the top.
- Short GZDoom smoke run (load + scripted walk) as an optional second gate.

## 3. Layered metrics

Implemented in `src/critic/layers.py`. `scripts/score_level.py` and `run_pipeline.py --score` write `data/scores/<name>.metrics.json`.

Produce one report per map (`data/scores/<name>.metrics.json`):

| Layer | How it is computed | Scale |
| --- | --- | --- |
| `playable` | hull gate, zero issues | 0 or 5 |
| `trajectory` | pass rate over the checks below | 0–5 |
| `design` | existing five-pillar rubric (heuristic caps kept) | 0–5 |
| `community` | gold Cacoward/Wadazine kNN (optional Ollama) | 0–5 |
| `headline` | 0 if not playable, else 0.50·trajectory + 0.30·design + 0.20·community | 0–5 |

Trajectory checks (from layout JSON, cheap):

- `path_reaches_exit`: critical path reaches the objective room
- `key_before_lock`: each key reachable without crossing its lock
- `weapon_before_peak`: first weapon reachable before the arena / peak room
- `early_combat_cap`: at most 1 weak enemy before the first weapon
- `lift_or_step_ok`: floor delta > 24 uses `kind: lift`
- `hub_return`: key detour returns through the hub before the gate
- `landmark_clearance`: solid props stay a player width (32u) off the portal walk axis. Peek cover beside the lane passes. A solid on the axis fails.
- `early_combat_cap`: weak enemies in `optional` or `secret` rooms, and in the corridor that only reaches them, do not count.

Vision criteria stay out of the headline. The headline's design term is the six-band structural score (`critic.bands`). Design repair still waits until that score is the one the loop edits.

Supports **RQ3**: do playable + trajectory scores agree with human fair-play outcomes better than design heuristics alone? The metric suite is only a contribution if this agreement is shown.

## 4. Verifier-guided repair loop (Rocktäschel)

Status: **R1–R4 prototype shipped**; R5 design-band faults + R6 compare script added. Trajectory checks return `code`, `room`, and `fix`. Hull issues carry optional `room`/`fix`. Design repair runs only after trajectory pass (≤2 rounds).

Grounding: open-endedness as "novel but learnable" artifacts; self-improvement loops (Promptbreeder); cheap, harsh simulators (NetHack Learning Environment) that make iteration affordable. Supports **RQ2**: does structured feedback fix more failures per round than free-form critique?

The generator proposes layout JSON. The compiler and `layered_metrics` accept or reject it. The model does not write a WAD. One fault is sent per round. A candidate is kept only when that fault clears and the hull gate still passes. Otherwise the previous layout is restored and the round counts as rejected.

### Message contract

Every fault the loop can send has the same fields:

| Field | Meaning |
| --- | --- |
| `layer` | `playable`, `trajectory`, or `design` |
| `code` | Hull code or trajectory code |
| `room` | Room id when the check has one |
| `fix` | Fix class |
| `detail` | One sentence |

`repair_faults` returns hull faults while playable is 0. Otherwise it returns the first failing trajectory check in `CHECKS` order. It does not parse prose.

### Accept rule

1. Playable 0: repair hull faults only.
2. Playable 5 with any trajectory miss: repair that first miss. Cap at 4 rounds.
3. Playable 5 and trajectory 5: stop. Design rounds exist only after R5, and then at most 2.

Each round is appended to `data/scores/<name>.repair.json` with the fault, the fix, whether it was accepted, and the check results before and after.

### Slices

**R1. Fault list.** Add `layer` on trajectory results. Extend `HullIssue` with optional `room` and `fix`. `repair_faults(metrics)` implements the order above. Test it on the brine landmark miss and on a prop that fails the hull gate.

**R2. Local fixes, no model.** `src/pipeline/repair.py` applies an edit in code when it is local:

- `use_lift`: set that connection's `kind` to `lift` when the floor delta is over 24.
- `shift_prop_off_portal`: move the named solid until landmark clearance passes, and keep it inside its room.

`scripts/repair_layout.py --layout --rounds N` runs R1 and R2 and writes the trace. Tests: a tall-step fixture and an on-midline prop clear that check with the hull still clean. These fix classes return "needs model" and do not invent geometry: `move_key_before_lock`, `route_key_through_hub`, `place_weapon_before_peak`, `reduce_early_trash`, `bind_exit_to_objective`, `add_weapon`, `add_hub`.

**R3. Model revise.** `revise_layout(layout, brief, fault)` in `stage2_layout.py`. Same system prompt as generation, plus: return a full layout, keep room ids, and change only what `fix` and `detail` require. Temperature 0.2. Schema-invalid JSON is a rejected round. CI uses a fake reviser with a canned edit. A live Ollama run is `repair_layout.py --ollama` on william, not a default test.

**R4. Driver.** The R2 script calls the model only for fix classes R2 does not handle. It rejects a playable regression, restores the previous layout, and stops at a trajectory pass or the round cap. The trace's accepted-round count is repairs-to-pass.

**R5. Design bands, then design repair.** The band score is in `critic.bands` and is already the headline's design term: breadcrumbs, intensity curve, choke points and arenas, symmetry, introduction, escalation, each 0–2, with the room-count multiplier left out. Vision proxies and annotations stay in `design.rubric_score`. Design rounds may run only on a map that already passes trajectory.

**R6. Archive and the comparison.** Tag each passing map with the patterns it contains (key loop, lift, closet) and keep one layout per pattern under `data/archive/`. The comparison uses one model and one round cap on a frozen brief list, three arms: no repair, one free-form critique paragraph, structured one-fault messages. Report verified-finishable rate, repairs-to-pass, and how many patterns the passing set covers. Start the briefs from `data/briefs/`. Run the comparison only after R4 accepts and rejects correctly on fixtures.

### Done when

- The tall step and the midline prop clear without a model, the trace is written, and the hull still passes.
- Key-behind-lock clears under the fake reviser, and a fake edit that breaks the hull is rejected.
- Design rounds cannot run before R5.
- The three-arm comparison is a script over a frozen brief list.

## 5. Designer gap (after the grader agrees with a walk)

Built in the grader: key-aware grid walk (`WALK_KEY_PATH` when the card is behind its door), optional wings left out of the early-combat cap, lane clearance at 32u so peek cover passes, and the headline design term as fixed bands.

Shipped toward mapper parity:

- **Repair R1–R5 + R6 script.** Fault list, local fixes, thick revise, accept/reject traces; design bands after trajectory; `compare_repair_arms.py`.
- **Switch and secret.** Schema `triggers` + writer remote switch bars and use/secret closets.
- **Rendered read.** `capture_level.py` + Ollama VLM critic (`unavailable` if down).
- **Human fair play.** `docs/fair_play_protocol.md` + `data/evals/fair_play_sheet.csv` + ingest.

Still stretch: live R6 Ollama table filled on william; style LoRA weights trained into WebUI; denser human ratings.

## 6. Diversity (stretch, after 1–4 are reliable)

R6 keeps one passing layout per pattern. This section is the fuller archive, after that loop accepts and rejects correctly.

- Quality–diversity archive over level patterns (L-hub, lift return, key loop, nukage hero walk, closet ambush), keeping only maps that pass the gate.
- Remix classic corpus parts (Guzdial & Riedl conceptual blending) as few-shot references.
- Report diversity of the passing set, not of all samples.

## 7. Training data

Two corpora, same JSONL (`data/train/sft.jsonl`):

- **Content building:** every hull-gated layout is a brief→JSON target, plus pillar-off-axis repair and classic-homage pairs. This is the Stage 2 contract.
- **Community comments:** idgames file metadata + player reviews mapped onto the five-pillar critic. Lessons sidecar feeds Stage 2. Live scrape is 1 req/s and does not download WADs; Cloudflare-blocked VMs use fixtures.

The graph student on this PC is Qwen3-0.6B LoRA. A separate QLoRA on a 3B coder is the william plan in this section. Until that adapter exists, the pack still helps as few-shot and lessons.

---

## Evaluation plan

- Fixed brief set: 30+ briefs across themes.
- Primary metric: verified-finishable rate (gate + trajectory pass), confirmed on a subset by human fair play without cheats.
- Secondary: repairs to pass, trajectory and design scores, diversity of passing maps.
- Baselines: rule-based generator; LLM flat JSON without IR; IR without gate; IR + gate + free-form critique.
- Ablations: remove one of IR, gate, structured feedback, classic few-shot.

## Milestones

| Date | Target |
| --- | --- |
| Oct 19 (mid) | IR schema + validator; gate as hard build step with regression tests; layered metrics on 10+ maps; failure gallery labeled by check; brief → IR → verified WAD demo |
| Nov | Critical-path block in schema; key-aware BFS; repair loop v1; brief set frozen; SFT pack |
| Dec 9 (poster) | Show R1–R4 on fixtures, plus one live trace if william is up. RQ2 numbers wait on R6. |
| Dec 15 (report) | R6 on the frozen brief list. Release compiler, gate, metrics, and the repair trace format. |

Oct 19 and Nov are the original schedule. Remaining repair work is the R1–R6 sequence above.

## References

- Riedl & Bulitko, *Interactive Narrative: An Intelligent Systems Approach*, AI Magazine 2013.
- Riedl, *Game AI as Storytelling* (experience management).
- Hartsook, Zook, Das, Riedl, *Toward Supporting Stories with Procedurally Generated Game Worlds* (GAME FORGE), CIG 2011.
- Guzdial & Riedl, *Automated Game Design via Conceptual Expansion*, AIIDE 2018.
- Hughes, Dennis, Parker-Holder, …, Rocktäschel, *Open-Endedness is Essential for Artificial Superhuman Intelligence*, ICML 2024.
- Fernando, …, Rocktäschel, *Promptbreeder: Self-Referential Self-Improvement via Prompt Evolution*, 2023.
- Küttler, …, Rocktäschel, *The NetHack Learning Environment*, NeurIPS 2020.
