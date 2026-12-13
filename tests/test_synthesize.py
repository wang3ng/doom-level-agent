"""Brief split, template faults, and local repairs. No torch."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.layers import trajectory_report  # noqa: E402
from train.briefs import HOLDOUT, TRAIN, frozen_briefs  # noqa: E402
from train.label_record import compact_layout, label_layout  # noqa: E402
from train.repair_local import apply_local_repairs  # noqa: E402
from train.synthesize import load_templates, mutate  # noqa: E402
from train.teacher import coerce_layout, parse_json_object  # noqa: E402


def test_split_is_frozen_thirty_plus():
    assert len(TRAIN) >= 20
    assert len(HOLDOUT) >= 8
    assert len(TRAIN) + len(HOLDOUT) >= 30
    ids = [row["brief_id"] for row in frozen_briefs()]
    assert len(ids) == len(set(ids))
    assert sum(row["split"] == "holdout" for row in frozen_briefs()) == len(HOLDOUT)


def test_compact_drops_prose():
    layout = load_templates()[0]
    compact = compact_layout(layout)
    assert "part_designs" not in compact
    assert "rooms" in compact
    assert all("design" not in room for room in compact["rooms"])


def test_key_behind_is_not_a_generator_target():
    layout = mutate(load_templates()[0], "key_behind")
    row = label_layout(layout, brief_id="brine", split="train", mode="key_behind", source="template", text="brief")
    assert row["trajectory_checks"]["key_before_lock"] is False
    assert row["generator_ok"] is False


def test_teacher_kind_and_endpoint_are_coerced():
    layout = coerce_layout(
        {
            "name": "x",
            "rooms": [
                {"id": "a", "x": 0, "y": 0, "w": 128, "h": 128},
                {"id": "b", "x": 256, "y": 0, "w": 128, "h": 128},
            ],
            "connections": [
                {"a": {"id": "a"}, "b": "b", "kind": "yellow_lock"},
            ],
            "things": [{"type": "player", "x": 64, "y": 64}],
            "notes": "drop me",
        }
    )
    assert layout["connections"][0]["kind"] == "door"
    assert layout["connections"][0]["lock"] == "yellow"
    assert layout["connections"][0]["a"] == "a"
    assert layout["things"][0]["type"] == "Player1Start"
    assert "notes" not in layout


def test_truncated_json_is_closed_before_parse():
    layout = parse_json_object('{"name":"x","rooms":[{"id":"a","x":0,')
    assert layout["name"] == "x"
    assert layout["rooms"][0]["id"] == "a"


def test_first_json_object_is_kept_when_the_sample_keeps_going():
    layout = parse_json_object('{"name":"x","rooms":[{"id":"a"}]} extra {"name":"no"}')
    assert layout["name"] == "x"
    assert len(layout["rooms"]) == 1


def test_tall_step_repair_uses_a_lift():
    broken = mutate(load_templates()[0], "tall_step")
    assert trajectory_report(broken)["checks"]["lift_or_step_ok"]["pass"] is False
    fixed, applied = apply_local_repairs(broken)
    assert "use_lift" in applied
    assert trajectory_report(fixed)["checks"]["lift_or_step_ok"]["pass"] is True
