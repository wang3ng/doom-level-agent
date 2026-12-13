#!/usr/bin/env python3
"""Brief to a room graph, a packed layout, and the grader. Writes a WAD when the hull passes."""

from __future__ import annotations

import argparse
import json
import site
import sys
from pathlib import Path

sys.path.insert(0, site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics  # noqa: E402
from pipeline.hull_gate import assert_hull_ok  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402
from train.briefs import frozen_briefs  # noqa: E402
from train.fit_lora import generate_layout, load_generator  # noqa: E402
from train.graph import expand_graph, layout_to_graph  # noqa: E402

DEFAULT_MODEL = ROOT / "data" / "train" / "graph" / "generator"


def realize(obj: dict, name: str) -> tuple[dict, dict]:
    rooms = obj.get("rooms") or []
    graph = layout_to_graph(obj) if rooms and isinstance(rooms[0], dict) and "x" in rooms[0] else obj
    return graph, expand_graph(graph, name=name)


def grade_brief(model_dir: Path, brief: dict, *, tok=None, model=None) -> dict:
    obj = generate_layout(model_dir, brief["text"], tok=tok, model=model)
    if obj is None:
        return {"brief_id": brief["brief_id"], "parsed": False, "playable_ok": False, "generator_ok": False}
    try:
        _graph, layout = realize(obj, brief["brief_id"])
        metrics = layered_metrics(layout)
    except (ValueError, KeyError, TypeError) as exc:
        return {
            "brief_id": brief["brief_id"],
            "parsed": True,
            "playable_ok": False,
            "generator_ok": False,
            "error": str(exc)[:240],
        }
    checks = {name: bool(item["pass"]) for name, item in metrics["trajectory"]["checks"].items()}
    playable = bool(metrics["playable"]["ok"])
    verified = playable and bool(checks) and all(checks.values())
    return {
        "brief_id": brief["brief_id"],
        "parsed": True,
        "playable_ok": playable,
        "generator_ok": verified,
        "headline": metrics["headline"],
    }


def holdout(model_dir: Path, report_path: Path) -> dict:
    briefs = [b for b in frozen_briefs() if b["split"] == "holdout"]
    tok, model = load_generator(model_dir)
    rows = []
    try:
        for brief in briefs:
            print(f"holdout {brief['brief_id']}", flush=True)
            rows.append(grade_brief(model_dir, brief, tok=tok, model=model))
    finally:
        del tok, model
    n = len(rows)
    parsed = sum(1 for row in rows if row["parsed"])
    playable = sum(1 for row in rows if row["playable_ok"])
    verified = sum(1 for row in rows if row["generator_ok"])
    summary = {
        "n": n,
        "parsed": parsed,
        "playable": playable,
        "verified_finishable": verified,
        "playable_rate": (playable / n) if n else 0.0,
        "verified_finishable_rate": (verified / n) if n else 0.0,
        "rows": rows,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"holdout verified-finishable {verified}/{n}  hull-playable {playable}/{n}  parsed {parsed}/{n}",
        flush=True,
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a level from a brief")
    parser.add_argument("text", nargs="?", default="", help="Brief text")
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--report", type=Path, default=ROOT / "data" / "train" / "graph" / "holdout_report.json")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "maps" / "generated.wad")
    args = parser.parse_args()
    if args.holdout:
        if not args.model.exists():
            print(f"Missing generator: {args.model}", file=sys.stderr)
            return 2
        holdout(args.model, args.report)
        return 0
    if not args.text.strip():
        print("Pass a brief, or --holdout", file=sys.stderr)
        return 2
    if not args.model.exists():
        print(f"Missing generator: {args.model}", file=sys.stderr)
        return 2
    obj = generate_layout(args.model, args.text)
    if obj is None:
        print("unparsed", flush=True)
        return 1
    _graph, layout = realize(obj, "generate")
    metrics = layered_metrics(layout)
    print(json.dumps({"playable": metrics["playable"]["ok"], "headline": metrics["headline"]}), flush=True)
    try:
        assert_hull_ok(layout)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    build_map(layout, args.out)
    print(args.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
