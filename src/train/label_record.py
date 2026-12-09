"""One grader label for a layout. The critic is trained to predict this record."""

from __future__ import annotations

from typing import Any


def label_layout(
    layout: dict[str, Any],
    *,
    brief: dict[str, str],
    mode: str,
    source: str,
    template: str,
) -> dict[str, Any]:
    from critic.layers import CHECKS, layered_metrics

    metrics = layered_metrics(layout)
    checks = metrics["trajectory"]["checks"]
    return {
        "brief_id": brief["id"],
        "split": "holdout" if brief["id"].startswith("h") else "train",
        "brief_text": brief["text"],
        "theme": brief["theme"],
        "mode": mode,
        "source": source,
        "template": template,
        "layout": layout,
        "playable": metrics["playable"]["score"],
        "playable_ok": bool(metrics["playable"]["ok"]),
        "trajectory_score": metrics["trajectory"]["score"],
        "trajectory_pass": {name: bool(checks[name]["pass"]) for name in CHECKS},
        "bands": metrics["design"]["bands"],
        "design_score": metrics["design"]["score"],
        "headline": metrics["headline"],
    }


def generator_ok(row: dict[str, Any]) -> bool:
    passes = row.get("trajectory_pass") or {}
    return bool(row.get("playable_ok")) and bool(passes) and all(passes.values())
