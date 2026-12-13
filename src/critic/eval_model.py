"""Layered eval model for generated DoomLayoutV0 maps.

playable (hull) → trajectory → design heuristics → community gold critic.
Headline is 0 if unplayable, else a weighted mix. Optional Ollama critic.
"""

from __future__ import annotations

from typing import Any

from critic.community import community_critic, ollama_critic
from critic.scorer import format_score_report, score_layout
from critic.trajectory import trajectory_report
from pipeline.hull_gate import audit_report

HEADLINE_W = {"trajectory": 0.50, "design": 0.30, "community": 0.20}


def evaluate_layout(
    layout: dict[str, Any],
    *,
    use_ollama: bool = False,
    annotations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    hull = audit_report(layout)
    playable = 5.0 if hull.get("ok") else 0.0

    design = score_layout(layout, annotations=annotations)
    design_score = (design.get("summary") or {}).get("overall")
    if not hull.get("ok"):
        design_score = 0.0

    traj = trajectory_report(layout)
    if use_ollama:
        try:
            community = ollama_critic(layout)
        except Exception as exc:  # noqa: BLE001
            community = community_critic(layout, design_report=design)
            community["ollama_error"] = str(exc)
            community["backend"] = "gold-knn (ollama-fallback)"
    else:
        community = community_critic(layout, design_report=design)

    comm_score = community.get("overall")
    if comm_score is None:
        comm_score = design_score

    if playable <= 0:
        headline = 0.0
    else:
        headline = round(
            HEADLINE_W["trajectory"] * float(traj["score"])
            + HEADLINE_W["design"] * float(design_score or 0.0)
            + HEADLINE_W["community"] * float(comm_score or 0.0),
            3,
        )

    verdict = "fail"
    if playable > 0 and headline >= 3.5:
        verdict = "pass"
    elif playable > 0:
        verdict = "weak"

    return {
        "layout_name": layout.get("name"),
        "verdict": verdict,
        "headline": headline,
        "layers": {
            "playable": playable,
            "trajectory": traj["score"],
            "design": design_score,
            "community": comm_score,
        },
        "weights": HEADLINE_W,
        "hull": hull,
        "trajectory": traj,
        "design": {
            "summary": design.get("summary"),
            "critical_path_score": design.get("critical_path_score"),
        },
        "community": community,
        "text": format_eval_report_from_parts(
            layout.get("name"),
            verdict,
            headline,
            playable,
            traj,
            design,
            community,
        ),
    }


def format_eval_report_from_parts(
    name: str | None,
    verdict: str,
    headline: float,
    playable: float,
    traj: dict[str, Any],
    design: dict[str, Any],
    community: dict[str, Any],
) -> str:
    lines = [
        f"Eval {name or '?'}: headline {headline}/5  verdict={verdict}",
        f"  playable={playable}/5  trajectory={traj.get('score')}/5  "
        f"design={(design.get('summary') or {}).get('overall')}  "
        f"community={community.get('overall')} ({community.get('backend')})",
        "",
    ]
    if playable <= 0:
        lines.append("UNPLAYABLE — hull gate failed; headline collapsed to 0.")
        lines.append("")
    fails = [c for c in traj.get("checks") or [] if not c.get("ok")]
    if fails:
        lines.append("Trajectory misses:")
        for c in fails:
            lines.append(f"  - {c['code']}: {c['detail']}")
        lines.append("")
    nearest = community.get("nearest") or []
    if nearest:
        lines.append("Nearest gold critics:")
        for n in nearest:
            lines.append(
                f"  - {n.get('title')} ({n.get('source')}) sim={n.get('similarity')}"
            )
        lines.append("")
    lessons = community.get("lessons") or []
    if lessons:
        lines.append("Lessons:")
        for lesson in lessons:
            lines.append(f"  - {lesson}")
        lines.append("")
    lines.append(format_score_report(design))
    return "\n".join(lines)


def format_eval_report(report: dict[str, Any]) -> str:
    return report.get("text") or json_fallback(report)


def json_fallback(report: dict[str, Any]) -> str:
    return (
        f"Eval {report.get('layout_name')}: "
        f"{report.get('headline')}/5 {report.get('verdict')}"
    )
