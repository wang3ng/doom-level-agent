"""Judge holdout: pairwise WAD ranking and gold Spearman."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.judge_eval import evaluate_judge, spearman  # noqa: E402


def test_spearman_helper():
    assert spearman([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0


def test_evaluate_judge_gates():
    report = evaluate_judge(ROOT)
    assert report["pairwise"]["n"] >= 6
    assert report["gates"]["pairwise_ge_90"]
    assert report["gates"]["generated_below_3_3"]
    assert report["gates"]["full_at_least_4_3"]
    assert report["gates"]["proto_feedback_grounded"]
    assert report["gates"]["brine_feedback_grounded"]
    assert report["gates"]["proto_not_osterity"]
    assert report["gold"]["n"] >= 6
    assert report["gates"]["gold_spearman_ge_0_6"]
    assert report["gates"]["holdout_unseen"]
    assert report["gates"]["holdout_stub_below_full"]
    assert report["gates"]["holdout_full_stable"]
    assert report["holdout"]["stub_n"] >= 2
    rights = {row["right"] for row in report["holdout"]["pairs"]}
    assert "simple" not in rights
    assert "proto_two_rooms" in rights
    assert report["pass"]


if __name__ == "__main__":
    test_spearman_helper()
    test_evaluate_judge_gates()
    print("ok")
