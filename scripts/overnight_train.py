#!/usr/bin/env python3
"""Label template edits with the layout grader, then LoRA-fit Qwen3-0.6B.

william is the 6 GB training machine. This script runs on whichever host
can import torch. The 30B teacher is not required.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.briefs import BRIEFS, split_of  # noqa: E402
from train.fit_lora import fit_adapter  # noqa: E402
from train.label_record import generator_ok, label_layout  # noqa: E402
from train.synthesize import MODES, load_templates, mutate_layout, repair_layout  # noqa: E402


def build_rows(limit: int | None) -> list[dict]:
    templates = load_templates()
    rows: list[dict] = []
    for brief in BRIEFS:
        for index, template in enumerate(templates):
            template_name = template.get("name", str(index))
            for mode in MODES:
                layout = mutate_layout(template, brief=brief, mode=mode, index=index)
                row = label_layout(
                    layout,
                    brief=brief,
                    mode=mode,
                    source="template_edit",
                    template=template_name,
                )
                row["split"] = split_of(brief["id"])
                rows.append(row)
                print(
                    f"labeled {row['brief_id']} {mode} {template_name} "
                    f"playable={row['playable']} headline={row['headline']}",
                    flush=True,
                )
                fixed = repair_layout(layout, mode)
                if fixed is not None:
                    repaired = label_layout(
                        fixed,
                        brief=brief,
                        mode=mode,
                        source="local_repair",
                        template=template_name,
                    )
                    repaired["split"] = split_of(brief["id"])
                    rows.append(repaired)
                    print(
                        f"repaired {repaired['brief_id']} {mode} "
                        f"playable={repaired['playable']} headline={repaired['headline']}",
                        flush=True,
                    )
                if limit is not None and len(rows) >= limit:
                    return rows
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Overnight Qwen grader training")
    parser.add_argument("--limit", type=int, default=None, help="Stop after this many labeled rows")
    parser.add_argument("--critic-steps", type=int, default=80)
    parser.add_argument("--generator-steps", type=int, default=80)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "train")
    parser.add_argument("--skip-fit", action="store_true")
    args = parser.parse_args()

    started = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = build_rows(args.limit)
    labeled = args.out / "labeled.jsonl"
    with labeled.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")

    train_rows = [row for row in rows if row["split"] == "train"]
    holdout_rows = [row for row in rows if row["split"] == "holdout"]
    passing = [row for row in train_rows if generator_ok(row)]
    summary: dict = {
        "host": "this-pc",
        "william": "unresolved",
        "model": "Qwen/Qwen3-0.6B",
        "rows": len(rows),
        "train_rows": len(train_rows),
        "holdout_rows": len(holdout_rows),
        "generator_pairs": len(passing),
        "labeled": str(labeled),
    }
    print(
        f"rows={len(rows)} train={len(train_rows)} holdout={len(holdout_rows)} "
        f"generator_pairs={len(passing)}",
        flush=True,
    )
    if not args.skip_fit:
        for kind, steps in (("critic", args.critic_steps), ("generator", args.generator_steps)):
            try:
                summary[kind] = fit_adapter(
                    train_rows,
                    kind=kind,
                    out_dir=args.out / "checkpoints" / kind,
                    steps=steps,
                )
            except (MemoryError, RuntimeError) as exc:
                text = str(exc).lower()
                if isinstance(exc, RuntimeError) and "memory" not in text and "alloc" not in text:
                    raise
                summary[kind] = {"kind": kind, "status": "oom", "error": str(exc)}
            print(kind, summary[kind], flush=True)
    summary["seconds"] = round(time.time() - started, 1)
    report = args.out / "overnight_report.json"
    report.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {report}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
