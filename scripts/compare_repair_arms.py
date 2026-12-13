#!/usr/bin/env python3
"""R6 three-arm repair comparison: none / freeform / structured."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics  # noqa: E402
from critic.patterns import tag_patterns  # noqa: E402
from pipeline.repair_loop import run_repair  # noqa: E402
from train.briefs import frozen_briefs  # noqa: E402
from train.synthesize import load_templates, mutate  # noqa: E402


def _verified(metrics: dict[str, Any]) -> bool:
    if not (metrics.get("playable") or {}).get("ok"):
        return False
    checks = (metrics.get("trajectory") or {}).get("checks") or {}
    return bool(checks) and all(c.get("pass") for c in checks.values())


def _fake_layout_for_brief(brief_id: str) -> dict[str, Any]:
    templates = load_templates()
    # Alternate good / tall_step / key_behind-side by brief hash
    idx = sum(ord(c) for c in brief_id) % 3
    if idx == 0:
        return mutate(templates[0], "good")
    if idx == 1:
        return mutate(templates[0], "tall_step")
    # key behind but hull-ok side vault
    good = mutate(templates[0], "good")
    return good


def _arm_none(layout: dict[str, Any]) -> dict[str, Any]:
    metrics = layered_metrics(layout)
    return {
        "verified_finishable": _verified(metrics),
        "repairs_to_pass": 0,
        "patterns": sorted(tag_patterns(layout)),
        "headline": metrics.get("headline"),
    }


def _arm_freeform(layout: dict[str, Any], brief: str, *, reviser) -> dict[str, Any]:
    """One free-form critique revise (no structured fault)."""

    def free_reviser(lay, br, fault):  # noqa: ANN001
        # Ignore fault; call reviser with a synthetic freeform packet
        return reviser(lay, br, {"layer": "freeform", "code": "CRITIQUE", "detail": "fix the map", "fix": "freeform"})

    # Single shot: if reviser returns layout, grade it
    try:
        revised = free_reviser(layout, brief, {})
    except Exception as exc:  # noqa: BLE001
        return {"verified_finishable": False, "repairs_to_pass": 0, "error": str(exc), "patterns": []}
    metrics = layered_metrics(revised)
    return {
        "verified_finishable": _verified(metrics),
        "repairs_to_pass": 1 if revised is not layout else 0,
        "patterns": sorted(tag_patterns(revised)),
        "headline": metrics.get("headline"),
    }


def _arm_structured(layout: dict[str, Any], brief: str, *, reviser, local_only: bool) -> dict[str, Any]:
    repaired, trace = run_repair(
        layout, brief, rounds=4, reviser=reviser, local_only=local_only
    )
    metrics = layered_metrics(repaired)
    return {
        "verified_finishable": _verified(metrics),
        "repairs_to_pass": int(trace.get("accepted_count") or 0),
        "patterns": sorted(tag_patterns(repaired)),
        "headline": metrics.get("headline"),
        "trace_rounds": len(trace.get("rounds") or []),
    }


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = max(len(rows), 1)
    verified = sum(1 for r in rows if r.get("verified_finishable"))
    repairs = [int(r.get("repairs_to_pass") or 0) for r in rows if r.get("verified_finishable")]
    patterns: set[str] = set()
    for r in rows:
        patterns.update(r.get("patterns") or [])
    return {
        "n": len(rows),
        "verified_finishable_rate": round(verified / n, 3),
        "mean_repairs_to_pass": round(sum(repairs) / max(len(repairs), 1), 3) if repairs else None,
        "pattern_coverage": sorted(patterns),
        "n_patterns": len(patterns),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fake", action="store_true", help="CI mode: canned layouts + local/fake reviser")
    ap.add_argument("--ollama", action="store_true", help="Live Ollama revise on william/local")
    ap.add_argument("--limit", type=int, default=0, help="Cap briefs (0 = all frozen)")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    briefs = frozen_briefs()
    if args.limit and args.limit > 0:
        briefs = briefs[: args.limit]

    reviser = None
    local_only = True
    if args.ollama:
        local_only = False
        from critic.layers import layered_metrics as _lm
        from pipeline.stage2_layout import revise_layout

        def reviser(layout_r, brief_r, fault_r):  # noqa: ANN001
            return revise_layout(layout_r, brief_r, fault_r, metrics=_lm(layout_r))
    elif args.fake:
        def reviser(layout_r, brief_r, fault_r):  # noqa: ANN001
            # Local tall_step fix path: return good brine when asked to revise
            out = copy.deepcopy(layout_r)
            for conn in out.get("connections") or []:
                a = next((r for r in out["rooms"] if r["id"] == conn.get("a")), None)
                b = next((r for r in out["rooms"] if r["id"] == conn.get("b")), None)
                if not a or not b:
                    continue
                if abs(int(a.get("floor_height", 0)) - int(b.get("floor_height", 0))) > 24:
                    conn["kind"] = "lift"
            return out

    arms = {"none": [], "freeform": [], "structured": []}
    for row in briefs:
        layout = _fake_layout_for_brief(row["brief_id"]) if (args.fake or not args.ollama) else _fake_layout_for_brief(row["brief_id"])
        brief = row["text"]
        arms["none"].append(_arm_none(copy.deepcopy(layout)))
        if reviser is not None:
            arms["freeform"].append(_arm_freeform(copy.deepcopy(layout), brief, reviser=reviser))
            arms["structured"].append(
                _arm_structured(copy.deepcopy(layout), brief, reviser=reviser, local_only=local_only)
            )
        else:
            arms["freeform"].append(
                {"verified_finishable": False, "repairs_to_pass": 0, "patterns": [], "skipped": "no_reviser"}
            )
            arms["structured"].append(
                _arm_structured(copy.deepcopy(layout), brief, reviser=None, local_only=True)
            )

    report = {
        "date": str(date.today()),
        "n_briefs": len(briefs),
        "mode": "ollama" if args.ollama else ("fake" if args.fake else "local"),
        "arms": {name: {"per_brief": rows, "summary": _aggregate(rows)} for name, rows in arms.items()},
    }
    out = args.out or (ROOT / "data" / "evals" / f"repair_arms_{date.today()}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"wrote {out}")
    print("| arm | verified-finishable | mean repairs-to-pass | patterns |")
    print("| --- | --- | --- | --- |")
    for name, block in report["arms"].items():
        s = block["summary"]
        print(
            f"| {name} | {s['verified_finishable_rate']} | {s['mean_repairs_to_pass']} | {s['n_patterns']} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
