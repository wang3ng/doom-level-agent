"""Local repairs for the train loop — thin wrapper over pipeline.repair."""

from __future__ import annotations

from typing import Any

from pipeline.repair import apply_all_local_repairs


def apply_local_repairs(layout: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    return apply_all_local_repairs(layout)
