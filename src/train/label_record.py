"""Turn a layout into the label record the critic learns and the generator filters on."""

from __future__ import annotations

from typing import Any

_DROP = {"design", "detail", "part_designs"}


def compact_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Drop prose fields so a training sequence stays inside the context window."""

    def walk(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: walk(v) for k, v in obj.items() if k not in _DROP and v is not None}
        if isinstance(obj, list):
            return [walk(v) for v in obj]
        return obj

    return walk(layout)


def label_layout(
    layout: dict[str, Any],
    *,
    brief_id: str,
    split: str,
    mode: str,
    source: str,
    text: str,
) -> dict[str, Any]:
    from critic.layers import layered_metrics

    metrics = layered_metrics(layout)
    traj = metrics["trajectory"]
    checks = {name: bool(item["pass"]) for name, item in traj["checks"].items()}
    playable_ok = bool(metrics["playable"]["ok"])
    all_checks = bool(checks) and all(checks.values())
    return {
        "brief_id": brief_id,
        "split": split,
        "mode": mode,
        "source": source,
        "text": text,
        "layout": compact_layout(layout),
        "playable": metrics["playable"]["score"],
        "playable_ok": playable_ok,
        "trajectory_score": traj["score"],
        "trajectory_pass": traj["n_pass"],
        "trajectory_checks": checks,
        "bands": metrics["design"]["bands"],
        "design_score": metrics["design"]["score"],
        "headline": metrics["headline"],
        "generator_ok": playable_ok and all_checks,
    }
