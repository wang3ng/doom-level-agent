"""WAD taste critic: fun / intrigue / story / design / art from any .wad."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.taste import (  # noqa: E402
    TASTE,
    load_taste_bank,
    overall_taste,
    pillars_to_taste,
    taste_from_text,
)
from critic.ollama_client import parse_ollama_json, pick_critic_model  # noqa: E402
from critic.wad_eval import evaluate_wad  # noqa: E402
from critic.wad_features import extract_wad_features  # noqa: E402
from wad.io import wad_kind  # noqa: E402
from critic.wad_model import load_wad_model  # noqa: E402
from train.wad_critic import build_taste_pack, write_taste_pack  # noqa: E402


def test_comment_maps_onto_taste_axes():
    fun = taste_from_text("This is fun and the combat is exciting.", vote=5)
    assert fun["fun"]["score"] is not None
    assert fun["fun"]["score"] >= 3.5
    ugly = taste_from_text("Ugly textures and a confusing maze. I got lost.", vote=2)
    assert ugly["art"]["score"] is not None
    assert ugly["art"]["score"] <= 2.5
    assert ugly["design"]["score"] is not None


def test_taste_bank_includes_gold_and_idgames():
    from train.community_harvest import load_community_reviews

    harvested = load_community_reviews()
    assert len(harvested) >= 25
    assert {r["source"] for r in harvested} >= {"cacowards", "wadazine", "idgames"}
    bank = load_taste_bank()
    sources = {c["source"] for c in bank}
    assert "cacowards" in sources
    assert "idgames" in sources
    assert "wadazine" in sources
    assert any(c.get("taste", {}).get("fun", {}).get("score") for c in bank)
    blob = json.dumps(bank).lower()
    assert "mapper@example.com" not in blob
    assert len(bank) >= 30


def test_classic_wad_features_project1():
    wad = ROOT / "data" / "corpus" / "wads" / "Project1.wad"
    assert wad.is_file()
    assert wad_kind(wad) == "classic"
    feats = extract_wad_features(wad)
    assert feats["player_starts"] >= 1
    assert feats["n_sectors"] >= 4
    assert "blob" in feats


def test_udmf_wad_features_brine():
    wad = ROOT / "data" / "maps" / "brine_pump_station.wad"
    assert wad.is_file()
    assert wad_kind(wad) == "udmf"
    feats = extract_wad_features(wad)
    assert feats["player_starts"] >= 1
    assert feats["n_sectors"] >= 4


def test_project1_neighbors_are_combat_not_noise():
    from critic.taste import rank_taste
    from critic.wad_features import extract_wad_features

    feats = extract_wad_features(ROOT / "data" / "corpus" / "wads" / "Project1.wad")
    ranked = rank_taste(feats, k=4)
    assert ranked
    top_sim, top = ranked[0]
    titles = " ".join(c.get("title") or "" for _, c in ranked).lower()
    # Tag overlap should prefer combat/key megawads over a 0.06 labyrinth miss.
    assert top_sim >= 0.12 or any(
        name in titles for name in ("valiant", "going down", "doghouse", "simulacrum")
    )
    assert "osterity" not in (top.get("title") or "").lower() or top_sim >= 0.15


def test_evaluate_wad_project1_has_taste():
    wad = ROOT / "data" / "corpus" / "wads" / "Project1.wad"
    report = evaluate_wad(wad, use_ollama=False)
    for dim in TASTE:
        assert report["taste"][dim]["score"] is not None
        assert 0 <= report["taste"][dim]["score"] <= 5
    assert 0 < report["headline"] <= 5
    assert report["verdict"] in {"pass", "weak", "fail"}
    assert report["nearest_comments"]
    assert report["kind"] == "classic"


def test_full_wad_scores_high_straightforward_stays_low():
    full = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "Project1.wad", use_ollama=False
    )
    william = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "William.wad", use_ollama=False
    )
    brine = evaluate_wad(
        ROOT / "data" / "maps" / "brine_pump_station.wad", use_ollama=False
    )
    proto = evaluate_wad(
        ROOT / "data" / "maps" / "proto_techbase_v1.wad", use_ollama=False
    )
    assert full["completeness"]["label"] == "full"
    assert full["completeness"]["score"] >= 0.70
    assert full["headline"] >= 4.4
    assert william["headline"] >= 4.4
    assert proto["completeness"]["label"] in {"stub", "straightforward"}
    assert proto["headline"] < 3.3
    assert brine["headline"] < full["headline"] - 0.4


def test_evaluate_wad_brine_udmf():
    wad = ROOT / "data" / "maps" / "brine_pump_station.wad"
    report = evaluate_wad(wad, use_ollama=False)
    assert report["kind"] == "udmf"
    assert report["taste"]["design"]["score"] is not None
    assert report["headline"] > 0
    assert "fun" in report["text"]


def test_train_wad_critic_writes_model():
    records, model = build_taste_pack(root=ROOT, use_ollama=False)
    assert model["n"] >= 4
    assert len(records) >= 30
    assert all(r.task == "taste" for r in records)
    # Gold cards are used at eval time; SFT is comments + wad summaries.
    ids = " ".join(r.id for r in records)
    assert "cacoward" not in ids
    out = ROOT / "data" / "train" / "wad_taste.jsonl"
    stats = write_taste_pack(records, model)
    assert Path(stats["jsonl"]).is_file()
    loaded = load_wad_model()
    assert loaded and loaded["n"] == model["n"]
    # Re-eval uses the fitted kNN.
    report = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "William.wad", use_ollama=False
    )
    assert report["wad_knn"]
    assert overall_taste(report["taste"]) == report["headline"]
    assert out.is_file()


def test_pick_qwen_prefers_small_then_coder():
    chosen = pick_critic_model(requested="qwen2.5:7b")
    assert chosen == "qwen2.5:7b"
    parsed = parse_ollama_json('```json\n{"taste": {"fun": {"score": 4}}}\n```')
    assert parsed["taste"]["fun"]["score"] == 4


def test_auto_ollama_falls_back_offline():
    wad = ROOT / "data" / "corpus" / "wads" / "Project1.wad"
    report = evaluate_wad(wad)  # auto: this VM has no Ollama
    assert report["headline"] > 0
    assert report["backend"] in {"comments+wad", "comments+wad (ollama-fallback)"} or report[
        "backend"
    ].startswith("qwen:")


if __name__ == "__main__":
    test_comment_maps_onto_taste_axes()
    test_taste_bank_includes_gold_and_idgames()
    test_classic_wad_features_project1()
    test_udmf_wad_features_brine()
    test_project1_neighbors_are_combat_not_noise()
    test_evaluate_wad_project1_has_taste()
    test_full_wad_scores_high_straightforward_stays_low()
    test_evaluate_wad_brine_udmf()
    test_train_wad_critic_writes_model()
    test_pick_qwen_prefers_small_then_coder()
    test_auto_ollama_falls_back_offline()
    print("ok")
