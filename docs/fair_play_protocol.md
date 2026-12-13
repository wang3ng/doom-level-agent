# Human fair-play protocol (RQ3)

Short sheet for a frozen brief subset. Raters play the generated PWAD in GZDoom/UZDoom **without cheats** and fill `data/evals/fair_play_sheet.csv`.

## Briefs (default subset)

Use holdout ids when possible: `hold_quay`, `hold_core`, `hold_silo`, `hold_pier`, `hold_vault`, `hold_kiln`, `hold_drain`, `hold_annex`.

## Checklist (per map)

| Field | Meaning |
| --- | --- |
| finishable | 1 if spawn→exit without cheats; 0 otherwise |
| key_ok | 1 if the key reads and is reachable before its lock |
| closet_ok | 1 if any closet ambush felt fair (or N/A) |
| exit_ok | 1 if the exit switch is obvious once the critical path is done |
| notes | Free text |

Optional 1–5 ratings (same CSV columns if used): `rate_read`, `rate_combat`, `rate_pace`.

## Procedure

1. Build or load the PWAD for the brief (`demo_level` / showcase / archived layout).
2. Play once on Hurt Me Plenty or equivalent.
3. Fill one CSV row; do not retry with knowledge of secrets unless the brief requires them.
4. Run `python scripts/ingest_fair_play.py` to correlate with `layered_metrics` headlines.

## Worked example

`brine_pump_station` self-play: finishable=1, key_ok=1, closet_ok=1, exit_ok=1 (see seed row in the CSV).
