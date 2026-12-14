# Doom Level Agent

Multimodal, tool-grounded **Doom / GZDoom** level design for Johns Hopkins **EN.601.762** *Multimodal Understanding and Generation* (Fall 2026).

Natural-language briefs (and optional concept images) become constrained **layout JSON**, then a deterministic compiler writes **UDMF `TEXTMAP`** into a PWAD that opens in **Ultimate Doom Builder (UDB)** and plays in **GZDoom**. Inference is intended to run locally on workstation **william** (Ollama + RTX 3060 Laptop, 6 GB), using free assets only (e.g. Freedoom).

| | |
| --- | --- |
| **Course** | EN.601.762 · Fall 2026 |
| **Proposal due** | Sep 16 (see [`proposal/proposal.pdf`](proposal/proposal.pdf)) |
| **Mid** | Oct 19 report + presentation |
| **Final** | Dec 9 poster · Dec 15 report |
| **Primary compute** | `william` → `~/projects/doom-level-agent` |
| **Local mirror** | `e:\projects\homeworks\doom-level-agent` (Windows) |

---

## Pipeline

```
brief (+ optional concept image)
        │
        ▼
┌───────────────────┐
│ Stage 1 · Image   │  william WebUI (SD 1.5) or SVG stub
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ Stage 2 · Layout  │  Ollama LLM/VLM → layout JSON (schema-validated)
└─────────┬─────────┘
          ▼
┌───────────────────┐
│ Stage 3 · Build   │  JSON → UDMF TEXTMAP → PWAD (.wad)
└─────────┬─────────┘
          ▼
   UDB (edit)  ·  GZDoom (play / screenshots)
          │
          ▼
┌───────────────────┐
│ Critic / Scorer   │  design rubric (5 pillars) + density metrics · VLM stub
└───────────────────┘
```

**Research framing:** the contribution is the checkable contract between generator and engine, not prompting. A critical-path intermediate representation, a verified compiler that refuses unplayable maps, layered metrics (playable / trajectory / design), and verifier-guided repair. The LLM is a swappable component. See [`proposal/proposal.pdf`](proposal/proposal.pdf) and [`docs/plan_directions.md`](docs/plan_directions.md).

**Design rule:** the LLM does not emit binary WADs. It fills a fixed JSON schema; Python owns geometry. Field guide + playtest hazards: `configs/prompts/layout_json_format.md` (also injected into Stage 2 / strong-brief prompts).

**Design scorer:** `configs/rubric/design_rubric.json` + `src/critic/scorer.py` scores navigation, pacing, mechanics (teach/test/twist), affordances, and narrative. Heuristics use layout JSON; vision-heavy criteria stay `unavailable` until annotation/VLM.

---

## Repository layout

```
doom-level-agent/
├── README.md                 ← keep current on every commit (see .cursor/rules)
├── requirements.txt
├── .gitignore
├── .cursor/rules/            ← project agent rules
├── proposal/
│   ├── proposal.md
│   ├── proposal.tex
│   └── proposal.pdf          ← verified-generation proposal (RQ1–RQ3)
├── mid-presentation.md       ← Oct 19 mid presentation / report requirements
├── configs/
│   ├── schema/layout.schema.json    ← DoomLayoutV0
│   └── rubric/design_rubric.json    ← 5-pillar scorer
├── src/
│   ├── pipeline/
│   │   ├── stage1_image.py   ← WebUI concept PNG (SSH) or SVG stub
│   │   ├── stage2_layout.py  ← Ollama → JSON + revise_layout
│   │   ├── stage3_build.py   ← JSON → WAD (refuses on hull-gate failure)
│   │   ├── hull_gate.py      ← overlaps, portal punch, prop×portal, r=16 walk BFS
│   │   ├── repair.py         ← one-fault local use_lift / shift_prop
│   │   ├── repair_context.py ← thick revise prompt packing
│   │   ├── repair_loop.py    ← R4 accept/reject + traces
│   │   └── validate.py
│   ├── udmf/
│   │   └── writer.py         ← TEXTMAP + minimal PWAD
│   ├── critic/
│   │   ├── metrics.py
│   │   ├── layers.py         ← playable / trajectory / design / headline
│   │   ├── bands.py          ← six structural design bands
│   │   ├── scorer.py         ← design rubric
│   │   └── vlm_critic.py     ← stub
│   └── train/
│       ├── briefs.py         ← 22 train / 10 holdout briefs
│       ├── synthesize.py     ← template faults from brine and nuclear
│       ├── label_record.py   ← grader label the critic learns
│       ├── repair_local.py   ← use_lift and shift_prop
│       ├── teacher.py        ← Ollama layout draft
│       ├── fit_lora.py       ← LoRA critic and generator
│       └── graph.py          ← short graph, grid packer
├── data/
│   ├── briefs/               ← text design briefs
│   ├── layouts/              ← layout JSON
│   ├── archive/              ← one accepted layout per repair pattern
│   ├── evals/                ← fair-play, repair-arm, and holdout baseline reports
│   ├── maps/                 ← generated .wad / .txt (often gitignored)
│   ├── scores/               ← rubric JSON reports (gitignored)
│   ├── train/                ← SFT JSONL (verified layouts + idgames comments)
│   └── screenshots/
├── assets/free/              ← free textures / WADs only (no commercial IWADs)
├── patches/                  ← playtest writer / hull notes
├── scripts/
│   ├── run_pipeline.py
│   ├── hull_audit.py         ← geometry hull + portal/void probes
│   ├── score_level.py
│   ├── generate_brief.py
│   ├── overnight_train.py    ← teacher sample, grade, LoRA fit
│   ├── train_watch.py        ← resume a failed fit phase
│   ├── generate_level.py     ← brief to graph, grader, optional WAD
│   ├── generate_difficulty_set.py ← easy / medium / hard student maps
│   ├── generate_prompt_set.py ← batch of student maps from distinct briefs
│   ├── baseline_inputs.py    ← greedy graph decode and flat-JSON LoRA
│   ├── compare_baselines.py  ← paired holdout replay
│   ├── demo_level.py         ← prompt, grader card, UZDoom (+ repair driver)
│   ├── repair_layout.py      ← R1–R5 repair CLI + traces
│   ├── build_showcase.py     ← pack layouts + grader + web/maps WADs
│   ├── fetch_web_player.py   ← GZDoom WASM + Freedoom into web/player/
│   ├── serve_showcase.py     ← static web/ + POST /api/generate
│   ├── concept_image.py      ← Stage 1 via william WebUI
│   ├── compare_repair_arms.py← R6 none/freeform/structured compare
│   ├── capture_level.py      ← GZDoom/UZDoom screenshots
│   ├── ingest_fair_play.py   ← fair-play CSV ↔ metrics
│   ├── scrape_idgames.py     ← idgames metadata + reviews (fixtures / live)
│   ├── build_sft_pack.py     ← verified + community → data/train/sft.jsonl
│   ├── harvest_reviews.py    ← gold critic index (Cacoward catalog + idgames)
│   ├── train_wad_critic.py   ← comments + WAD geometry → taste kNN / SFT
│   ├── fetch_public_wads.py  ← compact public PWADs (binaries, no TEXTFILEs)
│   ├── eval_level.py         ← layered eval model for generated layouts
│   ├── eval_wad.py           ← fun / intrigue / story / design / art for any .wad
│   ├── eval_judge.py         ← pairwise + holdout + gold Spearman gates
│   └── remote/               ← william WebUI / kohya / train_lora
├── web/                      ← interactive showcase (Netlify publish); see web/README.md
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── data/showcase.json
│   ├── maps/                 ← playable PWADs (tracked)
│   ├── serve.py              ← saved-map server with WASM headers
│   ├── README.md             ← clone-to-Launch steps
│   └── player/               ← ZDoomWeb engine (fetched, mostly gitignored)
├── netlify.toml              ← publish web/; rebuild showcase + player
├── tests/
│   ├── test_build.py
│   ├── test_hull_gate.py
│   ├── test_layers.py
│   ├── test_scorer.py
│   ├── test_synthesize.py
│   ├── test_train_sft.py
│   └── test_eval_model.py
└── docs/
    ├── plan_directions.md    ← plan: IR, gate, metrics, repair loop, diversity
    ├── fair_play_protocol.md ← human finishability sheet
    └── baseline_comparison.md ← five-arm holdout scores
```

---

## Status (update this table every commit)

| Area | Status | Notes |
| --- | --- | --- |
| JSON schema + validator | **done** | `configs/schema/layout.schema.json` |
| UDMF / PWAD writer | **playtested** | STEP bottoms, self-ref props, L-outline portals; **hull gate refuses bad WADs** |
| Hull / walkability | **gated** | `pipeline.hull_gate` + `scripts/hull_audit.py` (r=16 BFS, prop×portal, overlaps) |
| Stage 2 Ollama layout | **wired** | Default `qwen3-coder:30b` on william |
| Stage 1 concept image | **wired** | A1111 WebUI on william (SD 1.5, `--api :7860`). `stage1_image` calls it over SSH; SVG stub if down. `WEBUI_LORA=1` injects `<lora:dla_techbase:0.8>`; kohya train script on william. |
| Design rubric scorer | **v0.2 strict** | Heuristic caps 3.5 / 2.5 vision; gaps count as 1.0; 4–5 need annotation/VLM |
| Hull audit | **done** | `scripts/hull_audit.py` (HALF_PORTAL_APPEARANCE, portal punch, prop void) |
| Prototype WAD | **built** | `proto_techbase_v1` + playable `brine_pump_station` / `nuclear_plant_v0`; student sets `diff_*` and `brief_*` |
| VLM critic / GZDoom capture | **wired** | `scripts/capture_level.py` + Ollama multimodal `vlm_critic` (`--vlm` on `score_level`); returns `unavailable` if the VL model is down. |
| critical_path IR | **done** | Schema block + validator (optional never sole bridge); `expand_graph` fills nodes; Stage 2 emits graph-first. |
| Switch / secret writer | **done** | Schema `triggers` + remote switch bars + use/secret closets in UDMF writer. |
| Proposal PDF | **revised** | Verified-generation framing, RQ1–RQ3, Riedl / Rocktäschel grounding |
| Plan directions | **done** | `docs/plan_directions.md` |
| Layered metrics report | **v0 + bands** | Headline design term is six structural bands (`critic.bands`). Rubric float kept as `design.rubric_score`. Key-aware walk refuses a locked door until the card's room is entered. Optional wings are left out of the early-combat cap. Lane clearance is 32u. |
| Repair loop | **prototype** | R1–R5: hull/trajectory/design faults → local or thick `revise_layout` → accept/reject traces. R6: `scripts/compare_repair_arms.py` (`--fake` / `--ollama`). Pattern archive under `data/archive/`. |
| Qwen train loop | **prototype** | Student emits a room graph. `train.graph` packs it and moves a lock on the key room onto the hub. Critic trains on the graph; generator trains on hull passes. `train_watch.py` resumes a failed phase. `generate_level.py` reports hull-playable and verified-finishable. `demo_level.py` builds a PWAD and opens UZDoom. |
| Holdout baselines | **done** | Five arms on the 10 frozen briefs (`docs/baseline_comparison.md`). Grammar 10/10 verified, flat JSON 6/10, graph 6/10, unguided edits 5/10, fault-checked repair 9/10. |
| Showcase site | **done** | `web/` UI + typed prompts. Generate grades each sample, repairs, resamples until playable, then plays in GZDoom WASM. `serve_showcase.py` / `fetch_web_player.py`. |
| Training pack | **v0** | Verified layout SFT + idgames comment critic; `data/train/` (LoRA weights under `data/train/graph/` stay ignored). |
| Eval critic (gold) | **v0** | Cacoward/Wadazine/idgames holdout cards; gold-kNN (+ optional Ollama) |
| WAD taste critic | **v0.3** | Public contrastive PWADs + unseen holdout; Qwen notes-only; repair SFT from `feedback[]`; Stage 2 consumes per-map critic reports |
| Mid report + talk | **in progress** | Due Oct 19 (`mid-presentation.md`) |
| Human eval protocol | **wired** | `docs/fair_play_protocol.md` + `data/evals/fair_play_sheet.csv` + `scripts/ingest_fair_play.py`. |
| GitHub remote | **this repo** | |

**Changelog (newest first)**

- *Holdout baselines:* the same 10 briefs were decoded greedily from Qwen3-0.6B. The fixed grammar is 10/10 verified, flat JSON is 6/10, the room graph is 6/10 with a higher headline, unguided edits fall to 5/10, and fault-checked repair reaches 9/10. Scores are in `docs/baseline_comparison.md`.
- *Prompt set:* the graph student sampled twelve hull-playable maps from distinct briefs (`brief_quay` through `brief_foundry`). Eleven differ in roles, lock color, or monsters. `brief_kiln` is playable at 5/7 checks. `scripts/generate_prompt_set.py` writes the layouts and PWADs.
- *Difficulty set:* the graph student sampled three hull-playable maps (`diff_easy`, `diff_medium`, `diff_hard`). Arena monsters were set so the fights rise from one zombie, to two imps, to two shotgun guys and three imps. `scripts/generate_difficulty_set.py` writes the layouts and PWADs.
- *Showcase concept art:* `POST /api/generate` asks william's WebUI for a concept image while the map is built, and the page shows `maps/prompt-concept.png` next to the playable result.
- *Merge training pack:* idgames SFT, the WAD taste critic, and the public contrastive PWADs land beside the graph LoRA loop. LoRA weights under `data/train/graph/` stay ignored.
- *Demo launch:* `web/README.md` is the clone-to-Launch path. `web/serve.py` serves that directory with the WASM isolation headers; `serve_showcase.py` sends the same headers for Generate & play.
- *Showcase WADs:* `web/maps/*.wad` and `data/maps/demo.wad` are tracked so the in-browser demo and the local playable demo are in the repo. Freedoom stays out; `Doom2.wad` stays ignored.
- *Close remaining gaps:* `critical_path` IR + validator; switch/secret writer; R5 design-band repair; pattern archive; ≥30 frozen briefs; `compare_repair_arms.py`; fair-play protocol/CSV/ingest; `capture_level` + Ollama VLM; william `train_lora.sh` + `WEBUI_LORA` Stage 1 injection.
- *Verifier repair R1–R4:* `repair_faults` packs one structured fault; local `use_lift` / `shift_prop_off_portal` in `pipeline.repair`; thick-context `revise_layout` (grader card + field guide + classic + fix patterns); `run_repair` accept/reject with traces. CLI `scripts/repair_layout.py`; `demo_level` uses the driver.
- *Stage 1 WebUI:* william runs A1111 (SD 1.5, API `:7860`, medvram + SDP). `stage1_image` / `scripts/concept_image.py` call it over SSH; SVG stub if down. `scripts/remote/` installs conda py3.10, WebUI, `w-e-w/stablediffusion` fork, CLIP + xformers fixes, kohya LoRA scaffold (`dla_techbase`).
- *Graded generate loop:* `demo_level.build_playable` samples up to 8 graphs, runs the Python grader, applies local repairs, and resamples until hull-playable (preferring verified-finishable). Only then is a WAD written. Showcase `POST /api/generate` uses the same loop.
- *Typed prompts:* the showcase has a free-text brief box (presets only fill it). `scripts/serve_showcase.py` serves `web/` and `POST /api/generate`, then launches the playable PWAD in GZDoom WASM.
- *In-browser play:* Play launches GZDoom WASM ([ZDoomWeb](https://github.com/nbarkhina/ZDoomWeb)) with Freedoom Phase 2 and a UDMF PWAD. `fetch_web_player.py` downloads the engine; `build_showcase.py` writes saved `web/maps/*.wad`.
- *Showcase page:* `web/` is an interactive demo of the pipeline, map explorer (canvas), grader checks, room graph, frozen briefs, and holdout rates. Rebuild with `python scripts/build_showcase.py`. Netlify `publish = web`.
- *0.6B graph fit:* critic and generator each ran in their own process on Qwen3-0.6B (length 768). The second round trained the critic on 71 scored graphs and the generator on 61 hull passes. On the 8 frozen briefs the saved weights are 7/8 hull-playable and 5/8 verified-finishable. A generation that keeps writing after the JSON object is read as the first object only.
- *Playable demo:* `scripts/demo_level.py` samples up to four graphs, keeps the first hull pass, and otherwise packs a saved hull pass marked `backup`. It prints the Python grader (playable, trajectory, design, headline, seven checks) and the critic's predicted vector, writes `data/maps/demo.wad`, and opens UZDoom. `--smoke` loads MAP01 and quits.
- *Recoverable fit:* `scripts/train_watch.py` runs teacher, critic, generator, and holdout as separate processes and records phase, exit code, and the last error line in `data/train/graph/watch_state.json`. A CUDA out-of-memory starts a new process at length 512. A second round starts only when 4 of 8 holdout graphs parse and 2 are hull-playable. A second launch leaves a running phase alone.
- *Generate command:* `scripts/generate_level.py` turns a brief into a graph, packs it, and writes a WAD when the hull passes. `--holdout` prints hull-playable and verified-finishable on the 8 frozen briefs. The number to quote is verified-finishable.
- *Hub pack:* a lock drawn on the key room moves onto the hub, and the key and locked rooms pack on different sides so they do not face. Rescoring the 52 stored graphs left 42 hull-playable; verified-finishable went from 16 to 36, and hub-return misses among hull passes went from 25 to 5.
- *First Qwen fit:* Qwen3-0.6B LoRA after the 1.5B fit hit a CUDA error on the 4070. Critic loss fell from 3.85 to 0.06. The generator saw 5 hull-and-trajectory passes. On 8 held-out briefs the verified-finishable rate was 0/8; one sample parsed and failed the schema, the rest were not valid JSON.
- *Qwen train loop:* `scripts/overnight_train.py` freezes 20 train and 8 holdout briefs, labels template faults plus Ollama drafts with the current grader, repairs tall steps and midline props, then LoRA-fits a critic and a generator. The generator trains only on hull-and-trajectory passes. Weights and jsonl stay in gitignored `data/train/`.
- *Designer-gap grader:* key-aware spawn→exit walk (`WALK_KEY_PATH`); early-combat ignores optional and secret wings; portal-axis clearance is 32u so peek cover passes; headline design score is the 0–2 band mean of the six non-vision criteria. Switches, secrets, rendered critique, and the repair driver remain planned.
- *Repair loop plan:* `docs/plan_directions.md` §4 sequences R1 fault list, R2 local fixes (`use_lift`, `shift_prop_off_portal`), R3 `revise_layout`, R4 accept/reject driver, R5 design bands, R6 pattern archive and the three-arm comparison. One fault per round; a round is kept only when that fault clears and the hull still passes.
- *Layered metrics:* `src/critic/layers.py` scores playable (hull gate), trajectory (7 JSON checks: exit, key before lock, weapon before peak, early-combat cap, lift-or-step, hub return, 64u landmark clearance), design (rubric, kept separate from the hull collapse), and headline `0.65·trajectory + 0.35·design` (0 if unplayable). `scripts/score_level.py` and `run_pipeline.py --score` write `data/scores/<name>.metrics.json`. Failures carry a code, room, and fix class.
- *Judge v0.3.1:* a full map that misses pass (Trouble) cites the title-matched comment instead of “only polish.” `simple` is an unseen full-map stability check, not a ranking win. Repaired proto and brine rebuild and stay under 3.5.
- *Judge v0.3:* public idgames PWADs (`simple` holdout, `trouble`/`dickie02`/`hero` train); `proto_two_rooms` is an unseen stub; Qwen may only rewrite notes and extra `feedback[]` — headline stays comments+geometry; weak reports become repair SFT; Stage 2 `--previous-layout` injects that map's `feedback[]`. Do not raise brine/proto to pass.
- *Judge v0.2:* geometry-grounded `feedback[]` (axis / evidence / fix) instead of analog lesson paste; empty-parse praise is no longer `fail`; Project1 vs William get distinct labels; four synthetic hollow clones expand the kNN; `scripts/eval_judge.py` gates pairwise ranking and gold Spearman. Gold stay eval holdout.
- *Fullness:* complete WADs (size, combat, art, path) score high 4s — Project1/William **4.48 pass**. Short generated maps stay weak: brine **3.00 weak**, nuclear **3.17 weak**, proto **2.34 fail**. Title-matched pans can still drag a full map (Trouble **3.09 weak**). Unseen holdout: `simple` **4.47 pass**, `proto_two_rooms` **2.40 weak**.
- *Community harvest:* Cacoward / Wadazine / idgames / Doomworld comments in `data/train/community/reviews.json` train the WAD taste critic. Neighbors need tag overlap ≥ 0.12 so weak word-bag hits cannot steal another map's notes.
- *WAD taste critic:* score any classic or UDMF `.wad` on **fun, intrigue, story, design, art**. On william, Qwen (Ollama) reads the WAD + nearest player comments; otherwise comments + geometry kNN. Gold stays layout-SFT holdout.
- *Eval model:* harvest Cacoward catalogs + gold critic cards (holdout); layered scorer `playable / trajectory / design / community` via `scripts/eval_level.py`. Brine and nuclear **pass** (~3.8/5); proto maps stay weak. Optional `--ollama`. Gold stays out of SFT.
- *Training pack:* hull-gated layouts + corpus cards → brief/layout/repair JSONL; idgames reviews (fixtures, live scrape when unblocked) → critic SFT and `community_lessons.json` injected into Stage 2. See `data/train/README.md`.
- *Proposal + plan:* reframed proposal around a critical-path IR, verified compiler, layered metrics, and verifier-guided repair (RQ1–RQ3), grounded in Riedl (plot graphs, islands and bridges) and Rocktäschel (novel-but-learnable, self-improvement loops). Added `docs/plan_directions.md` and mid-presentation requirements.
- *Hull gate (required):* `pipeline.hull_gate` + `scripts/hull_audit.py` — overlaps, PROP_ON_PORTAL_MIDLINE, portal punch/lifts, PROP_VOID, r=16 walkability BFS spawn→exit. `stage3_build` **refuses to emit a WAD** on failure; scorer overall collapses to 0. Validator flags closet/room overlaps early. Stage 2 prompts bias landmark≥64–96u off portal mids and soft early combat.
- *Hub pillars off corridor axis:* brine `pump_hub` (608,192)→(720,300); nuclear `plant_hub` (528,176)→(660,280). Rebuilt both WADs; `scripts/hull_audit.py` PASS. Notes in `patches/hub_pillar_off_axis.md`.
- *Agent prompts:* documented DoomLayoutV0 field guide + brine/nuclear playtest hazards (`configs/prompts/layout_json_format.md`); wired into Stage 2 system prompt, strong describer, strong-brief builder, and schema descriptions.
- *Playtest writer / hull:* keep STEP bottoms on height-mismatched doors; tall cover/pillars as self-ref solids (no hollow one-sided void); L-outline portal punch (not AABB) for full doors on wing faces; layout: brine choke cover off corridor, nuclear start cover off spawn lane, nuclear `exit_bay` clear of arena closet. `scripts/hull_audit.py` PASS on brine (29/29) and nuclear (33/33). Notes in `patches/`.
- *Classic design corpus:* detailed part-by-part refs for Entryway, Hangar, Nuclear Plant, Underhalls, House of Pain + design primer; injected into Stage 2 / path describer / strong-brief / corpus card generation (`data/corpus/classic/`, `scripts/dump_classic_guidance.py`, `configs/prompts/strong_describer.md`).
- *Micro-design:* schema `part_designs` / `props` / `closets`; writer emits cover blocks, elevation, walk-open monster closets; strong brief + Stage 2 must describe each part; brine rebuilt with hallway cover, hub pillar, key pedestal, arena closet.
- *Keys/locks + hub return:* YellowCard + yellow-locked door; brine critical path forces alcove→hub→arena.
- *Strong-brief pipeline:* Cursor writes rubric cards; Ollama emits JSON (`build_from_strong_brief.py`); shipped playable `brine_pump_station.wad`.
- *Corpus v1:* 10 few-shot cards (Project1 + William Ollama briefs + 8 contrasting themes); `generate_corpus_cards.py`; Stage 2 pulls few-shots via `corpus.fewshot`.
- *Critical path agent:* classic WAD parser + key-aware sector BFS, clarity score, template/Ollama briefs; corpus cards for Project1/William; hooked into `score_layout`.
- *Author corpus:* copied `Project1.wad` / `William.wad` into `data/corpus/wads/` with stub cards for few-shot briefs.
- *Scorer v0.2:* stricter heuristics (caps 3.5 / 2.5 vision), complexity penalty for tiny maps, `overall_with_gaps`; proto_techbase ~1.7/5 not ~4.4.
- *UZDoom local runtime:* `doom/uzdoom.exe` + root `Doom2.wad` (gitignored); `scripts/play_level.py` smoke-loads `proto_techbase_v1.wad`.
- *Playable corridor stitch:* builder inserts corridor sectors and two-sided openings; shipped `proto_techbase_v1` layout/WAD (~4.37/5 rubric).
- *Design scorer:* five-pillar rubric (navigation, pacing, teach/test/twist, affordances, narrative) with JSON heuristics + annotation overrides; `scripts/score_level.py` and `--score` on the pipeline.
- *Initial public scaffold:* schema, UDMF builder, pipeline stubs, proposal TeX/PDF, brief generator, README + Cursor rule to refresh README each commit.

---

## Quick start

### Requirements

- **This PC (Avalon):** Python 3.10+, RTX GPU for the graph student LoRA (`requirements-train.txt`), optional local UZDoom + `Doom2.wad` (gitignored).
- **william (SSH host `william`):** Ollama teacher + A1111 WebUI on the 3060 (6 GB). Concept images and teacher drafts run there; do not run WebUI and a large Ollama model at the same time.
- Optional: Ultimate Doom Builder, GZDoom / UZDoom, [Freedoom](https://freedoom.github.io/) IWAD for redistribution-safe play.

### Install (this PC)

```bash
git clone https://github.com/wang3ng/doom-level-agent.git
cd doom-level-agent
python -m pip install -r requirements.txt
# only if you will LoRA-fit the graph student/critic:
python -m pip install -r requirements-train.txt
```

### 1) Build known layouts (no LLM)

```bash
python tests/test_build.py
python scripts/run_pipeline.py --layout data/layouts/proto_techbase_v1.json \
  --out data/maps/proto_techbase_v1.wad --score
python scripts/run_pipeline.py --layout data/layouts/brine_pump_station.json \
  --out data/maps/brine_pump_station.wad
python scripts/hull_audit.py
python tests/test_train_sft.py
python scripts/build_sft_pack.py
```

### 2) Concept art on william (Stage 1)

One-time setup (already scripted under `scripts/remote/`):

```bash
scp scripts/remote/*.sh william:~/sd/
ssh william 'chmod +x ~/sd/*.sh && bash ~/sd/william_setup_webui.sh'
ssh william 'bash ~/sd/william_setup_kohya.sh'   # LoRA dataset folder + kohya clone
```

Start / stop the API (port **7860**, `--medvram --opt-sdp-attention`, SD 1.5; no `--xformers` — the pip wheel often lacks CUDA):

```bash
ssh william 'bash ~/sd/start_webui.sh'
# log: ~/sd/webui.log — wait until sd-models responds
ssh william 'curl -s http://127.0.0.1:7860/sdapi/v1/sd-models | head'
ssh william 'bash ~/sd/stop_webui.sh'
```

From this PC (SSH BatchMode to `william`; default `WEBUI_VIA_SSH=1`):

```bash
python scripts/concept_image.py --probe
python scripts/concept_image.py "flooded pump station, yellow key, hub" --out data/screenshots/concept.png
# or with the pipeline:
python scripts/run_pipeline.py --brief data/briefs/some.txt --ollama --concept --out data/maps/from_brief.wad
```

If WebUI is down, Stage 1 writes an SVG stub instead of failing. Set `--no-stub` / `allow_stub=False` to require a real PNG.

**Env knobs (this PC):** `WEBUI_VIA_SSH=1` (default), `WEBUI_SSH_HOST=william`, `WEBUI_URL=http://127.0.0.1:7860` when tunneling locally. SSH must work non-interactively (`ssh william true`).

**Troubleshoot first boot:**
- CLIP / `pkg_resources`: `bash ~/sd/fix_clip.sh`, then restart.
- `Couldn't clone Stable Diffusion` (Stability-AI repo gone): `webui-user.sh` / `start_webui.sh` set `STABLE_DIFFUSION_REPO=https://github.com/w-e-w/stablediffusion.git`. Re-run `bash ~/sd/patch_webui_user.sh` if needed.
- `memory_efficient_attention` / xFormers CUDA: `pip uninstall xformers` in the WebUI venv (or `bash ~/sd/fix_attention.sh`); scripts use `--opt-sdp-attention`.
- Do not run WebUI and a large Ollama model together on the 3060.

**Style LoRA (optional, 6 GB):** put 30–80 captioned techbase stills in `william:~/sd/lora_data/20_dla_techbase/` (captions must include `dla_techbase`). Train with kohya_ss on SD 1.5 (dim 32, batch 1, 512, fp16, grad checkpoint). Copy the `.safetensors` into `~/sd/stable-diffusion-webui/models/Lora/` and add `<lora:name:0.8> dla_techbase` to prompts.

### 3) Interactive showcase (browser)

Launch steps for the `web/` subdirectory are in [`web/README.md`](web/README.md). Short form:

```bash
python scripts/fetch_web_player.py    # once: GZDoom WASM + Freedoom into web/player/ (gitignored)
python web/serve.py                   # http://127.0.0.1:8765/  saved maps, isolation headers
python scripts/serve_showcase.py      # same URL, plus POST /api/generate
```

Open **http://127.0.0.1:8765/**:

1. **Your prompt** — type a brief (presets only fill the box).
2. **Generate & play** — samples graphs, grades, repairs, resamples until hull-playable, writes `web/maps/prompt.wad`, launches GZDoom WASM.
3. Or **Launch** a saved map from the Play section.
4. Click the game view for mouse look (WASD move, click fire).

Plain `python -m http.server` can show the site but **cannot** run `/api/generate`.

### 4) Graph student + critic (this PC GPU)

Teacher graphs: Ollama on william (`qwen2.5-coder:7b-instruct-q4_K_M`). Student: **`Qwen/Qwen3-0.6B`** LoRA under gitignored `data/train/graph/`.

```bash
# recoverable overnight / morning pickup
python scripts/train_watch.py
# holdout rates (quote verified-finishable)
python scripts/generate_level.py --holdout
# one-shot demo map + optional UZDoom
python scripts/demo_level.py "a flooded pump station with a yellow key"
python scripts/demo_level.py --smoke --no-play
```

`demo_level` / showcase generate: up to 8 samples, Python grader each time, R1–R4 repair driver (local fixes; `--ollama` for model revise), resample if still unplayable; backup hull pass only if all fail. Prefer verified-finishable when available.

### 5) Verifier-guided repair (layout JSON)

```bash
# local-only rounds (use_lift / shift_prop); writes data/scores/<stem>.repair.json
python scripts/repair_layout.py --layout data/layouts/brine_pump_station.json --rounds 4
# live Ollama revise for needs_model faults (william):
python scripts/repair_layout.py --layout data/layouts/brine_pump_station.json --ollama
```

Each round: one fault packet → local fix or thick-context `revise_layout` → accept only if that fault clears and playable does not regress. Design-band faults run only after trajectory pass (≤2 rounds).

```bash
# R6 three-arm compare (CI fake reviser):
python scripts/compare_repair_arms.py --fake --limit 8
# live Ollama arms on william:
python scripts/compare_repair_arms.py --ollama --limit 8
# fair-play ingest:
python scripts/ingest_fair_play.py
# screenshots + VLM notes:
python scripts/capture_level.py --wad data/maps/brine_pump_station.wad
python scripts/score_level.py --layout data/layouts/brine_pump_station.json --vlm
# Stage 1 with style LoRA (after train_lora.sh on william):
set WEBUI_LORA=1
python scripts/concept_image.py "techbase hub" --out data/screenshots/concept.png
```

### 6) Play with a native engine

```bash
# repo-local UZDoom (not committed):
python scripts/play_level.py --file data/maps/brine_pump_station.wad
python scripts/play_level.py --smoke --file data/maps/demo.wad
# or Freedoom + GZDoom:
gzdoom -iwad path/to/freedoom2.wad -file data/maps/proto_techbase_v1.wad
```

Defaults for `play_level.py`: `doom/uzdoom.exe`, `Doom2.wad`, `data/maps/proto_techbase_v1.wad`.

## Critical path analysis

Extract a standard solution path from a classic WAD or layout JSON, score path clarity, and write a specific brief:

```bash
python scripts/analyze_path.py --wad data/corpus/wads/Project1.wad --card-out data/corpus/cards/project1.json
python scripts/analyze_path.py --wad data/corpus/wads/William.wad --card-out data/corpus/cards/william.json
# richer prose via Ollama (on william):
python scripts/analyze_path.py --wad data/corpus/wads/Project1.wad --ollama --card-out data/corpus/cards/project1.json
```

`score_layout()` also reports `critical_path_score` for generated JSON maps.

### Score a layout (design rubric)

```bash
python tests/test_scorer.py
python scripts/score_level.py --layout data/layouts/proto_two_rooms.json
python scripts/run_pipeline.py --layout data/layouts/proto_two_rooms.json --score
# rubric JSON + data/scores/<name>.metrics.json (playable / trajectory / design / headline)
```

Optional human/VLM overrides:

```bash
python scripts/score_level.py --layout data/layouts/proto_two_rooms.json \
  --annotations path/to/annotations.json
```

Annotation shape: `{ "mechanic_utilization": { "subversion": { "score": 4, "notes": "..." } } }` (0–5 scale).

### Training pack (SFT JSONL, no GPU)

Verified layouts plus idgames comments. Details: [`data/train/README.md`](data/train/README.md).

```bash
python scripts/scrape_idgames.py
python scripts/build_sft_pack.py
python scripts/harvest_reviews.py
python scripts/eval_level.py --all
python scripts/harvest_community.py
python scripts/train_wad_critic.py --offline
python scripts/eval_wad.py --offline --wad data/corpus/wads/Project1.wad
python scripts/eval_judge.py
python scripts/run_pipeline.py --layout data/layouts/proto_two_rooms.json \
  --out data/maps/proto_two_rooms.wad
# on william (Ollama + Qwen; auto-detected):
python scripts/eval_wad.py --wad data/corpus/wads/William.wad
python scripts/eval_wad.py --qwen qwen2.5:7b
python scripts/train_wad_critic.py --qwen qwen2.5:7b
```

`eval_wad.py` scores **fun / intrigue / story / design / art** from the `.wad` itself. On william it uses local **Qwen via Ollama** (prefer `CRITIC_MODEL`, else a pulled `qwen*` tag, else `qwen3-coder:30b`) few-shot with nearest player comments; if Ollama is down it falls back to comments + geometry kNN. Headline pass is ≥ 3.5. Gold Cacoward cards stay out of layout SFT.

## Layout JSON (v0)

See [`configs/schema/layout.schema.json`](configs/schema/layout.schema.json).

Minimum shape:

```json
{
  "name": "proto_two_rooms",
  "theme": "techbase",
  "brief": "...",
  "rooms": [
    { "id": "start", "x": 0, "y": 0, "w": 256, "h": 256 }
  ],
  "connections": [
    { "a": "start", "b": "arena", "kind": "corridor", "width": 64 }
  ],
  "things": [
    { "type": "Player1Start", "x": 128, "y": 128, "angle": 0 }
  ]
}
```

Validators require exactly one `Player1Start` and a connected room graph. Graph connectivity is not yet the same as playable geometry (rooms may still be separate sectors until corridor stitching lands).

---

## Course deliverables

| Date | Artifact |
| --- | --- |
| Sep 16 | Proposal one-pager (abstract 200–300 words + mid/final plans) |
| Oct 19 | Mid report (≤4 pp NeurIPS 2026) + in-class talk |
| Dec 9 | Final poster |
| Dec 15 | Final report (≤8 pp NeurIPS 2026) |

Source: [`proposal/`](proposal/).

---

## Assets and license

- **Code:** intended for course use; keep commercial Doom IWADs out of the tree.
- **Runtime assets:** Freedoom or other free WADs/textures only under `assets/free/`.
- Do not commit secrets, ngrok URLs with credentials, or private API keys.

---
