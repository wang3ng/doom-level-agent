"""Sample on william, score with the Python grader, LoRA-fit critic then generator on the local GPU."""

from __future__ import annotations

import site
import sys

sys.path.insert(0, site.getusersitepackages())

import argparse
import json
import traceback
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline.validate import validate_layout  # noqa: E402
from train.briefs import frozen_briefs  # noqa: E402
from train.fit_lora import fit, generate_layout, load_generator  # noqa: E402
from train.graph import coerce_graph, expand_graph, layout_to_graph  # noqa: E402
from train.label_record import label_layout  # noqa: E402
from train.repair_local import apply_local_repairs  # noqa: E402
from train.synthesize import template_jobs  # noqa: E402
from train.teacher import ollama_layout, ollama_layout_ssh  # noqa: E402

DEFAULT_TEACHER = "qwen2.5-coder:7b-instruct-q4_K_M"
DEFAULT_STUDENT = "Qwen/Qwen3-0.6B"


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def _done_keys(path: Path) -> set[tuple[str, str, str]]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        keys.add((row.get("source", ""), row.get("brief_id", ""), row.get("mode", "")))
    return keys


def _label_or_error(layout, **meta) -> dict:
    try:
        errors = validate_layout(layout)
        if errors:
            return {**meta, "error": "schema:" + errors[0][:240], "playable_ok": False, "generator_ok": False}
        return label_layout(layout, **meta)
    except Exception as exc:  # grader should not kill the overnight loop
        return {**meta, "error": f"{type(exc).__name__}: {exc}"[:240], "playable_ok": False, "generator_ok": False}


def _realize(obj: dict, name: str) -> tuple[dict, dict]:
    graph = coerce_graph(obj)
    return graph, expand_graph(graph, name=name)


def sample_teacher(path: Path, *, host: str, model: str, per_brief: int, timeout: float, via_ssh: bool) -> None:
    have = _done_keys(path)
    for brief in frozen_briefs():
        if brief["split"] != "train":
            continue
        for i in range(per_brief):
            mode = f"sample{i}"
            key = ("teacher", brief["brief_id"], mode)
            if key in have:
                continue
            print(f"teacher {brief['brief_id']} {mode}", flush=True)
            try:
                if via_ssh:
                    drafted = ollama_layout_ssh(brief["text"], model=model, timeout=timeout)
                else:
                    drafted = ollama_layout(brief["text"], host=host, model=model, timeout=timeout)
                graph, layout = _realize(drafted, brief["brief_id"])
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError, OSError, RuntimeError) as exc:
                print(f"  teacher fail {exc}", flush=True)
                _append(path, {"source": "teacher", "brief_id": brief["brief_id"], "split": "train", "mode": mode, "text": brief["text"], "error": str(exc)[:240], "playable_ok": False, "generator_ok": False})
                continue
            row = _label_or_error(layout, brief_id=brief["brief_id"], split="train", mode=mode, source="teacher", text=brief["text"])
            row["graph"] = graph
            if not row.get("playable_ok") and "layout" in row:
                repaired, applied = apply_local_repairs(row["layout"])
                if applied:
                    again = _label_or_error(repaired, brief_id=brief["brief_id"], split="train", mode=mode + "+repair", source="teacher", text=brief["text"])
                    again["graph"] = layout_to_graph(repaired)
                    again["repairs"] = applied
                    print(f"  repair {applied} playable={again.get('playable_ok')}", flush=True)
                    _append(path, again)
            print(f"  playable={row.get('playable_ok')} headline={row.get('headline')} err={row.get('error')}", flush=True)
            _append(path, row)


def write_templates(path: Path) -> None:
    have = _done_keys(path)
    for job in template_jobs():
        key = ("template", job["brief_id"], job["mode"])
        if key in have:
            continue
        graph = layout_to_graph(job["layout"])
        try:
            expanded = expand_graph(graph, name=f"{job['brief_id']}_{job['mode']}")
        except ValueError as exc:
            _append(path, {"source": "template", "brief_id": job["brief_id"], "split": "train", "mode": job["mode"], "text": job["text"], "error": str(exc)[:240], "playable_ok": False, "generator_ok": False})
            continue
        row = _label_or_error(expanded, brief_id=job["brief_id"], split="train", mode=job["mode"], source="template", text=job["text"])
        row["graph"] = graph
        print(f"template {job['brief_id']} {job['mode']} playable={row.get('playable_ok')} headline={row.get('headline')}", flush=True)
        _append(path, row)


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def holdout_eval(model_dir: Path, report_path: Path) -> dict:
    briefs = [b for b in frozen_briefs() if b["split"] == "holdout"]
    results = []
    tok, model = load_generator(model_dir)
    for brief in briefs:
        print(f"holdout {brief['brief_id']}", flush=True)
        try:
            layout = generate_layout(model_dir, brief["text"], tok=tok, model=model)
        except Exception:
            traceback.print_exc()
            layout = None
        if layout is None:
            results.append({"brief_id": brief["brief_id"], "parsed": False, "generator_ok": False})
            continue
        try:
            _graph, layout = _realize(layout, brief["brief_id"])
        except ValueError as exc:
            results.append({"brief_id": brief["brief_id"], "parsed": True, "generator_ok": False, "playable_ok": False, "error": str(exc)[:240]})
            continue
        row = _label_or_error(layout, brief_id=brief["brief_id"], split="holdout", mode="student", source="student", text=brief["text"])
        results.append({"brief_id": brief["brief_id"], "parsed": True, "generator_ok": bool(row.get("generator_ok")), "playable_ok": bool(row.get("playable_ok")), "headline": row.get("headline"), "error": row.get("error")})
    del tok, model
    n = len(results)
    ok = sum(1 for r in results if r["generator_ok"])
    playable = sum(1 for r in results if r.get("playable_ok"))
    summary = {"n": n, "verified_finishable": ok, "playable": playable, "rate": (ok / n) if n else 0.0, "rows": results}
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"holdout verified {ok}/{n} playable {playable}/{n}", flush=True)
    return summary


def sample_student(path: Path, model_dir: Path, mode: str) -> None:
    """Draw one layout per training brief from the current generator and grade it."""
    have = _done_keys(path)
    tok, model = load_generator(model_dir)
    for brief in frozen_briefs():
        if brief["split"] != "train":
            continue
        if ("student", brief["brief_id"], mode) in have:
            continue
        print(f"student {brief['brief_id']} {mode}", flush=True)
        try:
            layout = generate_layout(model_dir, brief["text"], tok=tok, model=model)
        except Exception as exc:
            print(f"  student fail {exc}", flush=True)
            _append(path, {"source": "student", "brief_id": brief["brief_id"], "split": "train", "mode": mode, "text": brief["text"], "error": str(exc)[:240], "playable_ok": False, "generator_ok": False})
            continue
        if layout is None:
            _append(path, {"source": "student", "brief_id": brief["brief_id"], "split": "train", "mode": mode, "text": brief["text"], "error": "unparsed", "playable_ok": False, "generator_ok": False})
            continue
        try:
            graph, layout = _realize(layout, brief["brief_id"])
        except ValueError as exc:
            _append(path, {"source": "student", "brief_id": brief["brief_id"], "split": "train", "mode": mode, "text": brief["text"], "error": str(exc)[:240], "playable_ok": False, "generator_ok": False})
            continue
        row = _label_or_error(layout, brief_id=brief["brief_id"], split="train", mode=mode, source="student", text=brief["text"])
        row["graph"] = graph
        if not row.get("playable_ok") and "layout" in row:
            repaired, applied = apply_local_repairs(row["layout"])
            if applied:
                again = _label_or_error(repaired, brief_id=brief["brief_id"], split="train", mode=mode + "+repair", source="student", text=brief["text"])
                again["graph"] = layout_to_graph(repaired)
                again["repairs"] = applied
                _append(path, again)
        print(f"  playable={row.get('playable_ok')} generator_ok={row.get('generator_ok')} headline={row.get('headline')}", flush=True)
        _append(path, row)
    del tok, model


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="http://127.0.0.1:11435")
    parser.add_argument("--via-ssh", action="store_true", default=True)
    parser.add_argument("--no-ssh", action="store_false", dest="via_ssh")
    parser.add_argument("--teacher-model", default=DEFAULT_TEACHER)
    parser.add_argument("--student-model", default=DEFAULT_STUDENT)
    parser.add_argument("--max-length", type=int, default=768)
    parser.add_argument("--phase", default="all", choices=("all", "sample-student", "critic", "generator"))
    parser.add_argument("--samples", type=int, default=2)
    parser.add_argument("--critic-steps", type=int, default=60)
    parser.add_argument("--gen-steps", type=int, default=80)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--skip-teacher", action="store_true")
    parser.add_argument("--skip-fit", action="store_true")
    parser.add_argument("--skip-holdout", action="store_true")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--skip-first-fit", action="store_true")
    parser.add_argument("--out", default=str(ROOT / "data" / "train"))
    args = parser.parse_args()

    out = Path(args.out)
    labeled = out / "labeled.jsonl"
    if args.phase == "sample-student":
        sample_student(labeled, out / "generator", "round2")
        return
    write_templates(labeled)
    if not args.skip_teacher and args.samples > 0:
        sample_teacher(labeled, host=args.host, model=args.teacher_model, per_brief=args.samples, timeout=args.timeout, via_ssh=args.via_ssh)
    rows = load_rows(labeled)
    train_rows = [r for r in rows if r.get("split") == "train" and not r.get("error")]
    gen_ok = sum(1 for r in train_rows if r.get("generator_ok"))
    print(f"labeled {len(rows)} train_scored {len(train_rows)} generator_ok {gen_ok}", flush=True)
    if args.skip_fit:
        return
    model_name = args.student_model
    if args.phase == "critic":
        critic = fit(train_rows, kind="critic", out_dir=out / "critic", model_name=model_name, steps=args.critic_steps, max_length=args.max_length)
        print(json.dumps(critic), flush=True)
        return
    if args.phase == "generator":
        gen = fit(train_rows, kind="generator", out_dir=out / "generator", model_name=model_name, steps=args.gen_steps, max_length=args.max_length)
        print(json.dumps(gen), flush=True)
        return
    if args.skip_first_fit:
        critic = {"skipped": True}
        gen = {"steps": 1, "skipped_fit": True}
    else:
        critic = fit(train_rows, kind="critic", out_dir=out / "critic", model_name=model_name, steps=args.critic_steps, max_length=args.max_length)
        gen = fit(train_rows, kind="generator", out_dir=out / "generator", model_name=model_name, steps=args.gen_steps, max_length=args.max_length)
    summary = {"student": model_name, "teacher": args.teacher_model, "critic": critic, "generator": gen, "generator_ok": gen_ok}
    if gen.get("steps", 0) > 0 and not args.skip_holdout:
        summary["holdout"] = holdout_eval(out / "generator", out / "holdout_report.json")
    if args.rounds >= 2 and gen.get("steps", 0) > 0:
        sample_student(labeled, out / "generator", "round2")
        rows = load_rows(labeled)
        train_rows = [r for r in rows if r.get("split") == "train" and not r.get("error")]
        summary["generator_ok_round2"] = sum(1 for r in train_rows if r.get("generator_ok"))
        summary["critic_round2"] = fit(train_rows, kind="critic", out_dir=out / "critic", model_name=model_name, steps=args.critic_steps, max_length=args.max_length)
        summary["generator_round2"] = fit(train_rows, kind="generator", out_dir=out / "generator", model_name=model_name, steps=args.gen_steps, max_length=args.max_length)
        if summary["generator_round2"].get("steps", 0) > 0 and not args.skip_holdout:
            summary["holdout_round2"] = holdout_eval(out / "generator", out / "holdout_report_r2.json")
    (out / "overnight_report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k != "holdout"}), flush=True)


if __name__ == "__main__":
    main()
