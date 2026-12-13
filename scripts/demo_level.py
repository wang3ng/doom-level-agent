#!/usr/bin/env python3
"""Prompt → graded, hull-playable PWAD → UZDoom. Resample/repair until the grader says playable."""

from __future__ import annotations

import argparse
import json
import site
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from critic.layers import layered_metrics  # noqa: E402
from generate_level import realize  # noqa: E402
from pipeline.hull_gate import assert_hull_ok  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402
from pipeline.validate import connectivity_ok, validate_layout  # noqa: E402
from pipeline.repair_loop import run_repair, write_repair_trace  # noqa: E402
from train.graph import expand_graph, layout_to_graph  # noqa: E402

OUT = ROOT / "data" / "train" / "graph"
WAD = ROOT / "data" / "maps" / "demo.wad"
REPAIR_TRACE = ROOT / "data" / "scores" / "demo.repair.json"
CHECKS = (
    "path_reaches_exit",
    "key_before_lock",
    "weapon_before_peak",
    "early_combat_cap",
    "lift_or_step_ok",
    "hub_return",
    "landmark_clearance",
)
DEFAULT_ATTEMPTS = 8


def _playable(layout: dict) -> bool:
    if validate_layout(layout) or not connectivity_ok(layout):
        return False
    try:
        assert_hull_ok(layout)
    except ValueError:
        return False
    return True


def grade_layout(layout: dict[str, Any]) -> dict[str, Any]:
    metrics = layered_metrics(layout)
    checks = {name: bool(item["pass"]) for name, item in metrics["trajectory"]["checks"].items()}
    playable_ok = bool(metrics["playable"]["ok"]) and _playable(layout)
    verified = playable_ok and bool(checks) and all(checks.values())
    return {
        "playable_ok": playable_ok,
        "generator_ok": verified,
        "playable": bool(metrics["playable"]["ok"]),
        "trajectory": metrics["trajectory"]["score"],
        "design": metrics["design"]["score"],
        "headline": metrics["headline"],
        "n_pass": metrics["trajectory"]["n_pass"],
        "n_checks": metrics["trajectory"]["n_checks"],
        "checks": {name: int(ok) for name, ok in checks.items()},
        "check_order": list(CHECKS),
        "failed_checks": [name for name, ok in checks.items() if not ok],
    }


def _fix_layout(
    graph: dict,
    layout: dict,
    *,
    brief: str = "",
    reviser=None,
    local_only: bool = True,
) -> tuple[dict, dict, dict, list[str]]:
    """Run R1–R4 repair driver; return graph, layout, grade, applied fix classes."""
    grade = grade_layout(layout)
    if grade["generator_ok"]:
        return graph, layout, grade, []

    repaired, trace = run_repair(
        layout,
        brief or str(layout.get("brief") or layout.get("name") or ""),
        rounds=4,
        reviser=reviser,
        local_only=local_only or reviser is None,
    )
    try:
        write_repair_trace(trace, REPAIR_TRACE)
    except OSError:
        pass
    repairs = [
        str(r.get("fix_class") or r.get("mode"))
        for r in trace.get("rounds") or []
        if r.get("accepted")
    ]
    try:
        graph2 = layout_to_graph(repaired)
        layout2 = expand_graph(graph2, name=str(repaired.get("name") or "repaired"))
        grade2 = grade_layout(layout2)
        grade2["repairs"] = repairs
        grade2["repair_trace"] = {
            "accepted_count": trace.get("accepted_count"),
            "rounds": len(trace.get("rounds") or []),
        }
        return graph2, layout2, grade2, repairs
    except (ValueError, KeyError, TypeError):
        grade2 = grade_layout(repaired)
        grade2["repairs"] = repairs
        return graph, repaired, grade2, repairs


def _backup(prefer_verified: bool = True) -> tuple[dict, dict, str, dict] | None:
    path = OUT / "labeled.jsonl"
    if not path.exists():
        return None
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if prefer_verified:
        rows = sorted(rows, key=lambda row: (not row.get("generator_ok"), not row.get("playable_ok")))
    for row in rows:
        graph = row.get("graph")
        if not row.get("playable_ok") or not graph:
            continue
        try:
            layout = expand_graph(graph, name=row.get("brief_id") or "backup")
        except (ValueError, KeyError, TypeError):
            continue
        text = row.get("text") or ""
        graph2, layout2, grade, repairs = _fix_layout(graph, layout, brief=text)
        if not grade["playable_ok"]:
            continue
        grade["repairs"] = repairs
        return graph2, layout2, text, grade
    return None


def _student_candidates(
    prompt: str,
    *,
    attempts: int,
    reviser=None,
    local_only: bool = True,
) -> list[tuple[dict, dict, dict, list[str], int]]:
    """Return graded candidates that are playable after optional repair."""
    gen = OUT / "generator"
    if not (gen / "adapter_config.json").exists():
        return []
    from train.fit_lora import generate_layout, load_generator

    try:
        tok, model = load_generator(gen)
    except Exception:
        return []
    found: list[tuple[dict, dict, dict, list[str], int]] = []
    try:
        for attempt in range(1, attempts + 1):
            print(f"sample {attempt}/{attempts}", flush=True)
            obj = generate_layout(gen, prompt, sample=True, tok=tok, model=model)
            if not obj:
                print(f"  unparsed", flush=True)
                continue
            try:
                graph, layout = realize(obj, "demo")
            except (ValueError, KeyError, TypeError) as exc:
                print(f"  realize fail: {exc}", flush=True)
                continue
            graph, layout, grade, repairs = _fix_layout(
                graph, layout, brief=prompt, reviser=reviser, local_only=local_only
            )
            if not grade["playable_ok"]:
                failed = ",".join(grade["failed_checks"]) or "hull"
                print(f"  flawed ({failed}); rebuild", flush=True)
                continue
            print(
                f"  playable headline={grade['headline']:.3f} checks={grade['n_pass']}/{grade['n_checks']}"
                + (f" repairs={repairs}" if repairs else ""),
                flush=True,
            )
            found.append((graph, layout, grade, repairs, attempt))
            if grade["generator_ok"]:
                break
    finally:
        del tok, model
    return found


def build_playable(
    prompt: str,
    *,
    attempts: int = DEFAULT_ATTEMPTS,
    reviser=None,
    local_only: bool = True,
) -> dict[str, Any]:
    """
    Sample until the Python grader marks the map playable.
    Prefers a verified-finishable sample; runs the R1–R4 repair driver then resamples if still flawed.
    Falls back to a saved hull-passing graph only after attempts are exhausted.
    """
    prompt = (prompt or "").strip() or "A short techbase: start, hub, key, locked arena, exit."
    history: list[dict[str, Any]] = []
    candidates = _student_candidates(
        prompt, attempts=attempts, reviser=reviser, local_only=local_only
    )
    for graph, layout, grade, repairs, attempt in candidates:
        history.append(
            {
                "attempt": attempt,
                "playable_ok": True,
                "generator_ok": grade["generator_ok"],
                "repairs": repairs,
                "failed_checks": grade["failed_checks"],
            }
        )
    if candidates:
        verified = [c for c in candidates if c[2]["generator_ok"]]
        pick = verified[0] if verified else candidates[0]
        graph, layout, grade, repairs, attempt = pick
        return {
            "prompt": prompt,
            "source": "student",
            "graph": graph,
            "layout": layout,
            "grader": grade,
            "repairs": repairs,
            "attempt": attempt,
            "attempts": attempts,
            "history": history,
        }

    saved = _backup(prefer_verified=True)
    if saved is None:
        raise RuntimeError("no playable map after resampling and no backup hull pass")
    graph, layout, _text, grade = saved
    return {
        "prompt": prompt,
        "source": "backup",
        "graph": graph,
        "layout": layout,
        "grader": grade,
        "repairs": grade.get("repairs") or [],
        "attempt": 0,
        "attempts": attempts,
        "history": history,
    }


def _card(result: dict[str, Any]) -> None:
    grade = result["grader"]
    bits = " ".join(f"{name}={grade['checks'].get(name, 0)}" for name in CHECKS)
    print(f"source: {result['source']}", flush=True)
    if result["source"] == "student":
        print(f"attempt: {result['attempt']}/{result['attempts']}", flush=True)
    if result.get("repairs"):
        print(f"repairs: {','.join(result['repairs'])}", flush=True)
    print(f"playable: {int(grade['playable_ok'])}", flush=True)
    print(f"trajectory: {grade['trajectory']}", flush=True)
    print(f"design: {grade['design']}", flush=True)
    print(f"headline: {grade['headline']}", flush=True)
    print(f"checks: {bits}", flush=True)
    critic_dir = OUT / "critic"
    graph = result.get("graph")
    if graph and (critic_dir / "adapter_config.json").exists():
        from train.fit_lora import load_generator, score_graph

        pred = None
        try:
            tok, model = load_generator(critic_dir)
            try:
                pred = score_graph(critic_dir, result["prompt"], graph, tok=tok, model=model)
            finally:
                del tok, model
        except Exception:
            pred = None
        print(f"critic: {json.dumps(pred, separators=(',', ':'))}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a playable demo map and open it")
    parser.add_argument("text", nargs="?", default="A short techbase: start, hub, key, locked arena, exit.")
    parser.add_argument("--attempts", type=int, default=DEFAULT_ATTEMPTS)
    parser.add_argument("--smoke", action="store_true", help="Launch UZDoom, load MAP01, and quit")
    parser.add_argument("--no-play", action="store_true")
    parser.add_argument(
        "--ollama",
        action="store_true",
        help="Use Ollama revise_layout for needs_model faults during repair",
    )
    args = parser.parse_args()
    reviser = None
    local_only = True
    if args.ollama:
        local_only = False
        from critic.layers import layered_metrics as _lm
        from pipeline.stage2_layout import revise_layout as _revise

        def reviser(layout_r, brief_r, fault_r):  # noqa: ANN001
            return _revise(layout_r, brief_r, fault_r, metrics=_lm(layout_r))

    try:
        result = build_playable(
            args.text, attempts=args.attempts, reviser=reviser, local_only=local_only
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not result["grader"]["playable_ok"]:
        print("grader refused: map is not playable", file=sys.stderr)
        return 1
    _card(result)
    build_map(result["layout"], WAD)
    print(WAD, flush=True)
    if args.no_play:
        return 0
    cmd = [sys.executable, str(ROOT / "scripts" / "play_level.py"), "--file", str(WAD)]
    if args.smoke:
        cmd.append("--smoke")
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
