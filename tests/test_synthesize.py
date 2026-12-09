"""Template edits produce the fault the mode names, and a good copy still passes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.label_record import label_layout  # noqa: E402
from train.synthesize import load_templates, mutate_layout, repair_layout  # noqa: E402

BRIEF = {"id": "t01", "theme": "brine pump", "text": "Coastal brine pump station."}


def test_good_brine_copy_passes_trajectory_and_hull():
    template = load_templates()[0]
    layout = mutate_layout(template, brief=BRIEF, mode="good", index=0)
    row = label_layout(layout, brief=BRIEF, mode="good", source="template_edit", template="brine")
    assert row["playable_ok"] is True
    assert all(row["trajectory_pass"].values())
    assert set(row["bands"]) == {
        "breadcrumbs",
        "intensity_curve",
        "choke_points_and_arenas",
        "symmetry_vs_asymmetry",
        "introduction",
        "escalation",
    }


def test_key_behind_fails_its_check_and_lift_repair_clears_the_step():
    template = json.loads((ROOT / "data" / "layouts" / "brine_pump_station.json").read_text())
    behind = mutate_layout(template, brief=BRIEF, mode="key_behind", index=0)
    behind_row = label_layout(behind, brief=BRIEF, mode="key_behind", source="template_edit", template="brine")
    assert behind_row["trajectory_pass"]["key_before_lock"] is False

    tall = mutate_layout(template, brief=BRIEF, mode="tall_step", index=0)
    tall_row = label_layout(tall, brief=BRIEF, mode="tall_step", source="template_edit", template="brine")
    assert tall_row["trajectory_pass"]["lift_or_step_ok"] is False
    fixed = repair_layout(tall, "tall_step")
    assert fixed is not None
    fixed_row = label_layout(fixed, brief=BRIEF, mode="tall_step", source="local_repair", template="brine")
    assert fixed_row["trajectory_pass"]["lift_or_step_ok"] is True
