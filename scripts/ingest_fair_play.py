#!/usr/bin/env python3
"""Correlate fair-play CSV with layered_metrics for RQ3 notes."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import layered_metrics  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sheet", type=Path, default=ROOT / "data" / "evals" / "fair_play_sheet.csv")
    ap.add_argument("--layouts", type=Path, default=ROOT / "data" / "layouts")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "evals" / "fair_play_report.json")
    args = ap.parse_args()

    rows = list(csv.DictReader(args.sheet.open(encoding="utf-8")))
    report = {"n": len(rows), "rows": []}
    for row in rows:
        bid = row.get("brief_id") or ""
        layout_path = args.layouts / f"{bid}.json"
        metrics = None
        if layout_path.exists():
            layout = json.loads(layout_path.read_text(encoding="utf-8"))
            metrics = layered_metrics(layout)
        entry = {
            "brief_id": bid,
            "human_finishable": int(row.get("finishable") or 0),
            "human_key_ok": int(row.get("key_ok") or 0),
            "auto_playable": None if metrics is None else bool(metrics["playable"]["ok"]),
            "auto_headline": None if metrics is None else metrics.get("headline"),
            "auto_trajectory": None if metrics is None else metrics["trajectory"]["score"],
            "agree_finishable": None,
        }
        if metrics is not None:
            entry["agree_finishable"] = entry["human_finishable"] == int(metrics["playable"]["ok"])
        report["rows"].append(entry)

    agrees = [r["agree_finishable"] for r in report["rows"] if r["agree_finishable"] is not None]
    report["finishable_agreement"] = round(sum(1 for a in agrees if a) / max(len(agrees), 1), 3) if agrees else None
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {args.out} agreement={report['finishable_agreement']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
