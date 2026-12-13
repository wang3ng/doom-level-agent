# Training pack

Two sources, one JSONL. The LLM still fills **layout JSON** only; this pack teaches that contract plus a critic that reads player comments.

| Source | What | Used for |
| --- | --- | --- |
| **Verified** | Hull-gated `data/layouts/*.json`, corpus cards, classic part_designs | Stage 2 SFT: brief → DoomLayoutV0, pillar-off-axis repair, brief-from-path |
| **Community** | idgames metadata + reviews (fixtures; live scrape when unblocked) | Critic SFT: comment → five-pillar JSON + short lessons injected into Stage 2 |
| **Gold holdout** | Cacoward catalogs + labeled critic cards (`data/train/eval/`) | Eval only — never mixed into layout SFT |
| **WAD taste** | idgames comments + WAD geometry (`wad_taste.jsonl`, `eval/wad_taste_model.json`) | Score any `.wad` on fun / intrigue / story / design / art |

## Build (offline, no GPU)

```bash
python tests/test_train_sft.py
python scripts/scrape_idgames.py              # fixtures (default)
python scripts/build_sft_pack.py              # data/train/sft.jsonl
# live harvest on william if Cloudflare is not in the way:
python scripts/scrape_idgames.py --live --out data/train/cache/idgames_files.json
```

`scripts/scrape_idgames.py --live` uses a 1 req/s crawl of public idgames **frontend** pages (and the JSON API when `--id` is passed). It does **not** download WAD zips. Emails and TEXTFILEs are stripped. If Cloudflare returns an interstitial, the script exits 2 and falls back to fixtures.

## Fine-tune (william, optional)

RTX 3060 Laptop 6 GB cannot full-finetune `qwen3-coder:30b`. Use the JSONL as:

1. **Prompt few-shot / lessons** (already wired): Stage 2 reads `community_lessons.json` when present.
2. **QLoRA on a 3B coder** (Unsloth / Axolotl) with `sft.jsonl` messages format, then `ollama create` the adapter. Keep `LAYOUT_MODEL` pointed at that tag.
3. Do **not** train on commercial IWAD lumps. Community TEXTFILEs stay truncated; reviews are short player comments.

## Evaluate generated layouts

Offline by default (hull + trajectory + rubric + gold-kNN critic). Optional Ollama:

```bash
python tests/test_eval_model.py
python scripts/harvest_reviews.py
python scripts/eval_level.py --layout data/layouts/brine_pump_station.json
python scripts/eval_level.py --all
# on william:
python scripts/eval_level.py --all --ollama
```

Headline is **0 if the hull gate fails**, else `0.50·trajectory + 0.30·design + 0.20·community`. Verdict: `pass` ≥ 3.5, `weak` if playable but below that, `fail` if unplayable.

Gold cards paraphrase public Cacoward / Wadazine / idgames commentary onto the five pillars. Do **not** dump them into `sft.jsonl`.

## WAD taste (fun / intrigue / story / design / art)

Geometry heuristics cannot tell if a map is *fun*. Player comments can. `scripts/train_wad_critic.py` fits a tiny kNN on labeled WADs (corpus cards + comment polarity) and writes `wad_taste.jsonl` for optional 3B QLoRA. `scripts/eval_wad.py` takes any `.wad`:

```bash
python tests/test_wad_eval.py
python tests/test_judge_eval.py
python scripts/train_wad_critic.py --offline
python scripts/eval_wad.py --offline --wad data/corpus/wads/William.wad
python scripts/eval_judge.py
python scripts/eval_wad.py   # every tracked map + corpus WAD
```

Headline is `0.25·fun + 0.20·intrigue + 0.15·story + 0.20·design + 0.20·art`. Gold cards are neighbors at eval time only.

On **william**, leave Ollama running. The critic auto-picks a Qwen tag (`CRITIC_MODEL`, else `qwen2.5:7b` if pulled — fits the 6 GB card — else the layout `qwen3-coder:30b`). Qwen reads the WAD summary + nearest comments; the kNN/heuristic keep it calibrated. `--offline` skips the LLM.

## Community harvest (train the taste critic)

Player comments are in `data/train/community/reviews.json` (Cacoward writeups, Wadazine reviews, idgames votes, Doomworld threads). Direct doomworld.com HTTP is Cloudflare 403 here; the file was filled via Exa. Gold cards stay eval holdout.

```bash
python scripts/harvest_community.py
python scripts/train_wad_critic.py --offline
python tests/test_wad_eval.py
```

Neighbors need **tag overlap ≥ 0.12** before their scores blend — a 0.06 word-bag hit no longer pastes Osterity notes onto unrelated maps.

**Full vs straightforward:** completeness (size, combat, population, art, path) decides how high a WAD can score. A finished 70-sector map with dozens of monsters can reach the high 4s (Project1 / William **4.48 pass**). A short hub-and-exit layout stays weak even if it has a key (brine **3.00 weak**, proto **2.34 fail**). Community praise cannot inflate a stub. Title-matched comments *can* drag a finished map (Trouble **3.09 weak**).

**Judge v0.2:** reports include `feedback[]` (`axis`, `severity`, `evidence`, `fix`) from this WAD's geometry — proto cites 5 sectors / 3 monsters, not Osterity. Empty-parse praise (Pirate Doom II, Eviternity) is no longer `fail`. Title-matched comments beat tag-kNN. Four synthetic hollow clones (no combat / no art / stub size / no path) expand the kNN so it can tell a full map from a hollow one. `scripts/eval_judge.py` checks pairwise ranking and Spearman vs gold excerpts. Gold cards stay holdout.

**Judge v0.3 remaining plan:** `data/corpus/wads/public/` holds compact public PWADs (binaries only). `simple` and `proto_two_rooms` are listed in `data/train/eval/holdout.json` and never enter kNN fit. `simple` is an unseen full map (stability), and `proto_two_rooms` is the unseen stub used for ranking. A full map under the pass line cites its title-matched comment. Qwen on william rewrites notes / extra feedback; it does not move the headline. Weak generated maps get a `repair` SFT record from `apply_feedback_repairs`; rebuilding those repairs keeps the headline under 3.5. Stage 2 honors per-map `feedback[]` via `--previous-layout` or `--feedback`. Brine and proto stay below pass.

Chat schema (one JSON object per line):

```json
{"id": "...", "source": "verified|community", "task": "layout|repair|critic|brief", "messages": [{"role":"system"},{"role":"user"},{"role":"assistant"}]}
```
