# Baseline comparison

Paired comparison on the 10 frozen holdout briefs. Every learned arm uses Qwen3-0.6B, greedy decoding, and at most 800 new tokens. The machine-readable scores are in `data/evals/baselines/baseline_report.json`.

Playable means the hull gate passes. Verified-finishable means playable and all seven trajectory checks pass. The headline is 0 when the map is unplayable, and otherwise `0.65 * trajectory + 0.35 * design`. Prompt features count only literal requests in the brief: matching key and lock, a hub, a choke, a shotgun, an exit switch, and a lift whose floors differ. A feature is counted only when the brief asks for it.

## Arms

| Arm | What was generated |
| --- | --- |
| Rules | One fixed five-room plan: start, hub, key room, arena, exit. The lock color is the first of red, yellow, or blue in the brief, otherwise yellow. There is no lift and no choke room. |
| Flat JSON | A LoRA trained for 300 steps on the same 100 playable training records as the graph generator. Seed 42. The target is coordinate JSON, not a room graph. Final loss 0.037. |
| Graph | The on-disk graph generator. It emits a room graph. Coordinates are packed afterward. This is the round-2 holdout decode: 9/10 playable and 6/10 verified. |
| Freeform repair | Up to four greedy edits from that same generator. The last patch that parsed is kept, with no check that the edit fixed the fault. |
| Structured repair | The same patches, in the same order. A patch is kept only when the repair loop clears the reported fault and playability does not regress. |

`hold_vault` produced a patch that did not parse, so both repair arms left that map unchanged. `hold_intake` saved two patches and then stopped because the GPU ran out of memory.

## Results

Counts are out of 10.

| Arm | Playable | Verified | Mean headline | Prompt features met |
| --- | --- | --- | --- | --- |
| Rules | 10 | 10 | 4.417 | 0.85 |
| Flat JSON | 8 | 6 | 3.100 | 0.70 |
| Graph | 9 | 6 | 3.524 | 0.80 |
| Freeform repair | 6 | 5 | 2.382 | 0.53 |
| Structured repair | 10 | 9 | 4.076 | 0.73 |

The grammar is a solvable skeleton, so it passes every holdout. It misses the briefs that ask for a lift or a choke. On the learned arms, the graph is ahead of flat JSON on headline (3.524 vs 3.100) and on prompt features (0.80 vs 0.70). Both are 6/10 verified. Flat JSON fails `hold_drain` and `hold_annex` outright. The graph fails the schema on `hold_silo` because an optional room is the only bridge on the critical path, so that map scores 0.

## Repair

Freeform edits made four maps unplayable: `hold_pier`, `hold_drain`, `hold_annex`, and `hold_gantry`. The failures are a missing player start, an empty layout list, a lock with no key, and combat or clearance checks. Two maps improved: `hold_silo` went from unplayable to verified, and `hold_kiln` went from playable-but-unverified to verified. The other already-verified maps stayed verified. Net result: 6/10 playable and 5/10 verified, below the unrepaired graph.

Structured repair kept every map that was already playable and accepted the edits that cleared a fault. `hold_silo`, `hold_kiln`, and `hold_annex` became verified. `hold_vault` stayed playable and unverified, because there was no patch to apply. The remaining six maps were already verified and stayed that way. Net result: 10/10 playable and 9/10 verified, mean headline 4.076.

Repair can drop a literal prompt feature while fixing a trajectory fault. On `hold_kiln`, structured repair went from 3 of 4 prompt features to 1 of 4. On `hold_silo`, both repair arms went from 3 of 4 to 2 of 4. The prompt-feature rate for structured repair is 0.73, below the unrepaired graph's 0.80.

## Per brief

Each cell is playable / verified, then the headline.

| Brief | Rules | Flat | Graph | Freeform | Structured |
| --- | --- | --- | --- | --- | --- |
| hold_quay | 1/1, 4.417 | 1/1, 3.979 | 1/1, 4.125 | 1/1, 4.125 | 1/1, 4.125 |
| hold_core | 1/1, 4.417 | 1/0, 3.196 | 1/1, 4.125 | 1/1, 4.125 | 1/1, 4.125 |
| hold_silo | 1/1, 4.417 | 1/1, 4.125 | 0/0, 0 | 1/1, 4.125 | 1/1, 4.125 |
| hold_pier | 1/1, 4.417 | 1/1, 4.125 | 1/1, 4.125 | 0/0, 0 | 1/1, 4.125 |
| hold_vault | 1/1, 4.417 | 1/1, 4.125 | 1/0, 3.196 | 1/0, 3.196 | 1/0, 3.196 |
| hold_kiln | 1/1, 4.417 | 1/0, 3.196 | 1/0, 3.196 | 1/1, 4.125 | 1/1, 4.125 |
| hold_drain | 1/1, 4.417 | 0/0, 0 | 1/1, 4.708 | 0/0, 0 | 1/1, 4.708 |
| hold_annex | 1/1, 4.417 | 0/0, 0 | 1/0, 3.515 | 0/0, 0 | 1/1, 3.979 |
| hold_gantry | 1/1, 4.417 | 1/1, 4.125 | 1/1, 4.125 | 0/0, 0 | 1/1, 4.125 |
| hold_intake | 1/1, 4.417 | 1/1, 4.125 | 1/1, 4.125 | 1/1, 4.125 | 1/1, 4.125 |

Graph and flat misses that stay unverified are `key_before_lock` and `hub_return`, except `hold_annex`, which misses only `hub_return`.

## DoomGAN, scored separately

Giacomello, Lanzi, and Loiacono (IEEE GEM 2018, arXiv:1804.09154) train a GAN on image channels of community Doom maps. Their published scores are visual: entropy difference, structural similarity, encoding error, and corner error. The conditional network stays slightly closer to human maps on structural similarity and corner count. Those results are training curves, so the paper has no playability rate.

Their released conversion of 64 generated maps (`DanieleLoiacono/DoomGAN`, set 1 and set 2) was run through this project's path tracer. 49 of 64 reach an exit. Mean sector coverage on that path is 0.29. Every map has zero keys and four exits. The authors say the start, the exits, and the teleporters were placed for the demo, and that the image-to-WAD converter is preliminary. The separate video example does reach the exit, covers 0.75 of its sectors, and contains a blue key and a red key. That 49/64 figure is a geometry check on converted images. It is a different measurement from the 9/10 and 6/10 above.

## What this does and does not show

On this 10-brief set, the room graph beats flat JSON on the headline and on literal prompt features, with the same verified count. Structured repair raises verified-finishable from 6/10 to 9/10. Unguided edits lower it to 5/10. The fixed grammar still has the highest verified count, because every brief is realized as the same solvable plan.

The repair sample is short by one unparsed patch and one run that stopped on GPU memory. Prompt-feature checks do not judge combat pacing or whether the map matches the brief's setting. No arm was played by a human rater in this comparison.
