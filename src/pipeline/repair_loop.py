"""R4 accept/reject repair driver with thick-context traces."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

from critic.layers import layered_metrics, repair_faults
from pipeline.repair import LOCAL_FIXES, apply_local_fix
from pipeline.repair_context import build_revise_prompt, context_digest

Reviser = Callable[[dict[str, Any], str, dict[str, Any]], dict[str, Any]]


def _metrics_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    playable = metrics.get("playable") or {}
    traj = metrics.get("trajectory") or {}
    return {
        "playable_ok": bool(playable.get("ok")),
        "playable_score": playable.get("score"),
        "trajectory_score": traj.get("score"),
        "n_pass": traj.get("n_pass"),
        "n_checks": traj.get("n_checks"),
        "headline": metrics.get("headline"),
        "failed": [
            name
            for name, check in (traj.get("checks") or {}).items()
            if not check.get("pass")
        ],
        "hull_codes": [
            issue.get("code") for issue in (playable.get("issues") or []) if issue.get("code")
        ],
    }


def _fault_cleared(before_fault: dict[str, Any], after: dict[str, Any]) -> bool:
    """True if the targeted fault is gone (named check passes, or hull code absent)."""
    layer = before_fault.get("layer")
    if layer == "trajectory":
        name = before_fault.get("name")
        if not name:
            return not repair_faults(after)
        row = ((after.get("trajectory") or {}).get("checks") or {}).get(name) or {}
        return bool(row.get("pass"))
    if layer == "design":
        name = before_fault.get("name")
        bands = ((after.get("design") or {}).get("bands") or {})
        if not name or name not in bands:
            return False
        try:
            return int(bands[name]) >= 2
        except (TypeError, ValueError):
            return False
    # playable / hull — clear this issue (by code+detail), or whole hull pass
    if (after.get("playable") or {}).get("ok"):
        return True
    code = before_fault.get("code")
    detail = before_fault.get("detail")
    if not code:
        return False
    issues = (after.get("playable") or {}).get("issues") or []
    for issue in issues:
        if issue.get("code") != code:
            continue
        if detail and (issue.get("message") or issue.get("detail")) == detail:
            return False
        if not detail:
            return False
    return True


def run_repair(
    layout: dict[str, Any],
    brief: str = "",
    *,
    rounds: int = 4,
    reviser: Reviser | None = None,
    local_only: bool = False,
    archive: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    One-fault-per-round loop. Accept only if the target fault clears and playable stays OK.

    If ``reviser`` is None and the fix needs a model, the round is rejected (unless
    ``local_only`` which skips model attempts entirely).
    """
    current = copy.deepcopy(layout)
    brief = brief or str(current.get("brief") or current.get("name") or "")
    trace: dict[str, Any] = {
        "layout_name": current.get("name"),
        "brief": brief,
        "rounds_cap": rounds,
        "rounds": [],
        "accepted_count": 0,
        "design_rounds": 0,
        "final": {},
    }
    design_rounds = 0
    max_design_rounds = 2

    for round_i in range(1, rounds + 1):
        before_metrics = layered_metrics(current)
        faults = repair_faults(before_metrics)
        if not faults:
            break
        # One fault per round: first hull issue, trajectory miss, or design band.
        fault = faults[0]
        if fault.get("layer") == "design":
            if design_rounds >= max_design_rounds:
                break
            design_rounds += 1
            trace["design_rounds"] = design_rounds
        previous = copy.deepcopy(current)
        mode = "none"
        rejected_reason: str | None = None
        fix_class = fault.get("fix")
        prompt_digest = context_digest(brief, fault)

        if fix_class in LOCAL_FIXES:
            edited, status = apply_local_fix(current, fault)
            if status == "applied" and edited is not None:
                current = edited
                mode = "local"
            elif status == "needs_model":
                mode = "none"
                rejected_reason = "local_fix_unavailable"
            else:
                mode = "local"
                rejected_reason = "local_noop"
        elif local_only or reviser is None:
            mode = "none"
            rejected_reason = "needs_model_no_reviser"
        else:
            mode = "model"
            try:
                revised = reviser(current, brief, fault)
                if not isinstance(revised, dict) or "rooms" not in revised:
                    rejected_reason = "invalid_revise_json"
                    current = previous
                else:
                    current = revised
            except Exception as exc:  # noqa: BLE001 — round reject
                rejected_reason = f"revise_error:{type(exc).__name__}:{exc}"[:200]
                current = previous

        after_metrics = layered_metrics(current)
        playable_before = bool((before_metrics.get("playable") or {}).get("ok"))
        playable_ok = bool((after_metrics.get("playable") or {}).get("ok"))
        cleared = _fault_cleared(fault, after_metrics) if rejected_reason is None else False

        accepted = False
        if rejected_reason is None:
            # Prefer naming a playable regression over "uncleared" when both apply.
            if playable_before and not playable_ok:
                rejected_reason = "playable_regression"
            elif cleared:
                accepted = True
                trace["accepted_count"] += 1
            else:
                rejected_reason = "fault_uncleared"
        if not accepted:
            current = previous
            after_metrics = layered_metrics(current)

        round_rec: dict[str, Any] = {
            "round": round_i,
            "fault": fault,
            "fix_class": fix_class,
            "mode": mode,
            "accepted": accepted,
            "metrics_before": _metrics_summary(before_metrics),
            "metrics_after": _metrics_summary(after_metrics),
            "context_digest": prompt_digest,
        }
        if mode == "model":
            round_rec["prompt_chars"] = len(
                build_revise_prompt(previous, brief, fault, metrics=before_metrics)
            )
        if rejected_reason:
            round_rec["rejected_reason"] = rejected_reason
        trace["rounds"].append(round_rec)

        # Stop early if nothing left to fix on the restored/accepted layout
        if not repair_faults(layered_metrics(current)):
            break
        if not accepted and mode == "none" and rejected_reason == "needs_model_no_reviser":
            # Further rounds cannot progress without a reviser for this fault class.
            break

    final_metrics = layered_metrics(current)
    traj = final_metrics.get("trajectory") or {}
    checks = traj.get("checks") or {}
    verified = bool((final_metrics.get("playable") or {}).get("ok")) and bool(checks) and all(
        c.get("pass") for c in checks.values()
    )
    archived: list[str] = []
    if verified and archive:
        try:
            from critic.patterns import archive_layout

            archived = archive_layout(current)
        except Exception:  # noqa: BLE001
            archived = []
    trace["final"] = {
        "metrics": _metrics_summary(final_metrics),
        "remaining_faults": repair_faults(final_metrics),
        "repairs_to_pass": trace["accepted_count"],
        "verified_finishable": verified,
        "archived_patterns": archived,
    }
    return current, trace


def write_repair_trace(trace: dict[str, Any], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace, indent=2), encoding="utf-8")
    return path
