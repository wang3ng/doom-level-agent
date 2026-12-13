"""Thick prompt packing for verifier-guided revise rounds."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from critic.layers import format_metrics

_PROMPTS = Path(__file__).resolve().parents[2] / "configs" / "prompts"
_REVISE_PATH = _PROMPTS / "repair_revise.md"
_PATTERNS_PATH = _PROMPTS / "repair_patterns.md"
_FORMAT_MAX = 6000


def load_repair_revise_addendum() -> str:
    try:
        return _REVISE_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return (
            "Revise the layout JSON for one fault only. Keep room ids. "
            "Output JSON only."
        )


def _pattern_for_fix(fix: str | None) -> str:
    if not fix:
        return ""
    try:
        text = _PATTERNS_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""
    needle = f"## {fix}"
    if needle not in text:
        return ""
    chunk = text.split(needle, 1)[1]
    next_h = chunk.find("\n## ")
    if next_h >= 0:
        chunk = chunk[:next_h]
    return (needle + chunk).strip()


def _field_guide_excerpt() -> str:
    from pipeline.design_detail import load_layout_json_format

    text = load_layout_json_format()
    if len(text) > _FORMAT_MAX:
        return text[:_FORMAT_MAX] + "\n…(truncated)"
    return text


def build_revise_prompt(
    layout: dict[str, Any],
    brief: str,
    fault: dict[str, Any],
    *,
    metrics: dict[str, Any] | None = None,
) -> str:
    """User message for revise_layout — fault + grader + guide + classic + pattern + JSON."""
    parts: list[str] = [
        "Revise this Doom layout for ONE verifier fault. Return full JSON only.",
        "",
        "## Brief",
        brief.strip() or "(none)",
        "",
        "## Fault packet",
        json.dumps(fault, indent=2),
    ]
    if metrics:
        parts.extend(["", "## Grader card", format_metrics(metrics)])
        name = fault.get("name")
        checks = ((metrics.get("trajectory") or {}).get("checks") or {})
        if name and name in checks:
            parts.extend(
                [
                    "",
                    f"## Failing check `{name}`",
                    json.dumps(checks[name], indent=2),
                ]
            )

    pattern = _pattern_for_fix(fault.get("fix"))
    if pattern:
        parts.extend(["", "## Fix-class pattern", pattern])

    try:
        from pipeline.design_detail import classic_guidance_for

        classic = classic_guidance_for(brief or str(layout.get("theme") or ""), k=2)
        if classic:
            parts.extend(
                [
                    "",
                    "## Classic micro-design refs (do not copy room ids)",
                    classic,
                ]
            )
    except Exception:
        pass

    guide = _field_guide_excerpt()
    if guide:
        parts.extend(["", "## Field guide / playtest hazards", guide])

    parts.extend(
        [
            "",
            "## Current layout JSON",
            json.dumps(layout, indent=2),
            "",
            "Keep room ids. Change only what fix/detail require. JSON only.",
        ]
    )
    return "\n".join(parts)


def context_digest(
    brief: str,
    fault: dict[str, Any],
    *,
    classic_ids: list[str] | None = None,
) -> dict[str, Any]:
    brief_hash = hashlib.sha1((brief or "").encode("utf-8")).hexdigest()[:12]
    return {
        "brief_sha1_12": brief_hash,
        "fault": {
            "layer": fault.get("layer"),
            "code": fault.get("code"),
            "fix": fault.get("fix"),
            "room": fault.get("room"),
            "name": fault.get("name"),
        },
        "classic_ids": classic_ids or [],
    }
