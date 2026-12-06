"""WAD taste critic: fun / intrigue / story / design / art from any .wad."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from critic.taste import (  # noqa: E402
    TASTE,
    apply_vote_fallback,
    load_taste_bank,
    overall_taste,
    pillars_to_taste,
    taste_from_text,
    taste_has_score,
    verdict_from_overall,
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


def test_vote_fallback_praise_is_not_fail():
    empty = {dim: {"score": None, "notes": ""} for dim in TASTE}
    filled = apply_vote_fallback(
        empty,
        vote=5,
        text="Bite-sized maps full of character, not long hauls.",
    )
    assert taste_has_score(filled)
    assert overall_taste(filled) >= 3.5
    assert verdict_from_overall(overall_taste(filled)) == "pass"


def test_feedback_cites_this_map_not_analog():
    proto = evaluate_wad(
        ROOT / "data" / "maps" / "proto_techbase_v1.wad", use_ollama=False
    )
    brine = evaluate_wad(
        ROOT / "data" / "maps" / "brine_pump_station.wad", use_ollama=False
    )
    full = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "Project1.wad", use_ollama=False
    )
    assert proto["feedback"]
    blob = json.dumps(proto["feedback"]).lower()
    assert "osterity" not in blob
    assert "labyrinth" not in blob
    assert "sector" in blob or str(proto["features"]["n_sectors"]) in blob
    assert "monster" in blob or str(proto["features"]["n_monsters"]) in blob
    brine_blob = json.dumps(brine["feedback"]).lower()
    assert "combat" in brine_blob or "monster" in brine_blob
    assert "wing" in brine_blob or "hub" in brine_blob
    assert full["lessons"]
    assert all("bleh" not in x.lower() for x in proto["lessons"])
    assert "fun" in proto["text"] and "fix:" in proto["text"]


def test_project1_william_training_labels_differ():
    from train.wad_critic import labeled_wad_example

    p = labeled_wad_example(ROOT / "data" / "corpus" / "wads" / "Project1.wad")
    w = labeled_wad_example(ROOT / "data" / "corpus" / "wads" / "William.wad")
    diffs = [
        dim
        for dim in TASTE
        if abs(p["taste"][dim]["score"] - w["taste"][dim]["score"]) >= 0.08
    ]
    assert len(diffs) >= 2
    assert p["taste"]["fun"]["score"] != w["taste"]["fun"]["score"]
    assert "military" in p["taste"]["fun"]["notes"].lower() or "spine" in p["taste"]["fun"]["notes"].lower()
    assert "key" in w["taste"]["intrigue"]["notes"].lower() or "castle" in w["taste"]["story"]["notes"].lower()


def test_hollow_clones_expand_knn():
    records, model = build_taste_pack(root=ROOT, use_ollama=False)
    ids = " ".join(r.id for r in records)
    assert "synth:" in ids
    assert "hollow_combat" in ids
    assert model["n"] >= 8
    assert "cacoward" not in ids
    praise = [
        json.loads(r.messages[-1]["content"])
        for r in records
        if "pirate" in r.id.lower() or "eviternity" in r.id.lower()
    ]
    assert praise
    for row in praise:
        assert row["verdict"] != "fail"
        assert (row.get("overall") or 0) >= 3.5


def test_auto_ollama_falls_back_offline():
    wad = ROOT / "data" / "corpus" / "wads" / "Project1.wad"
    report = evaluate_wad(wad)  # auto: this VM has no Ollama
    assert report["headline"] > 0
    assert report["backend"] in {"comments+wad", "comments+wad (ollama-fallback)"} or report[
        "backend"
    ].startswith("qwen")


def test_failed_full_map_cites_title_comment():
    trouble = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "public" / "trouble.wad",
        use_ollama=False,
    )
    project = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "Project1.wad", use_ollama=False
    )
    first = trouble["feedback"][0]
    blob = json.dumps(trouble["feedback"]).lower()
    assert trouble["headline"] < 3.5
    assert trouble["completeness"]["label"] == "full"
    assert first["axis"] == "fun"
    assert first["severity"] == "major"
    assert "trouble on titan" in first["evidence"].lower()
    assert "not fun" in first["evidence"].lower() or "fun 2." in first["evidence"].lower()
    assert "only polish" not in blob
    assert "already reads as a full level" not in blob
    assert "only polish" in json.dumps(project["feedback"]).lower() or project["headline"] >= 3.5


def test_title_matched_pans_drag_trouble():
    trouble = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "public" / "trouble.wad",
        use_ollama=False,
    )
    full = evaluate_wad(
        ROOT / "data" / "corpus" / "wads" / "Project1.wad", use_ollama=False
    )
    assert trouble["completeness"]["label"] == "full"
    assert trouble["headline"] < 3.5
    assert full["headline"] - trouble["headline"] >= 0.8


def test_qwen_notes_do_not_own_headline():
    from critic import wad_eval
    from critic.taste import TASTE

    wad = ROOT / "data" / "corpus" / "wads" / "Project1.wad"
    fake = {
        dim: {"score": 1.0, "notes": f"{dim} cites 99 sectors", "method": "qwen:fake"}
        for dim in TASTE
    }
    fake["_feedback"] = [
        {
            "axis": "fun",
            "severity": "major",
            "evidence": "3 monsters in 5 sectors",
            "fix": "Add a second fight after the shotgun.",
        }
    ]
    orig_taste = wad_eval.ollama_wad_taste
    orig_pick = wad_eval.pick_critic_model
    wad_eval.ollama_wad_taste = lambda *a, **k: fake
    wad_eval.pick_critic_model = lambda requested=None, api_base=None: "qwen2.5:7b"
    try:
        offline = evaluate_wad(wad, use_ollama=False)
        online = evaluate_wad(wad, use_ollama=True)
    finally:
        wad_eval.ollama_wad_taste = orig_taste
        wad_eval.pick_critic_model = orig_pick
    assert online["headline"] == offline["headline"]
    assert online["backend"].startswith("qwen-notes:")
    assert "99 sectors" in online["taste"]["fun"]["notes"]
    extra = json.dumps(online["feedback"]).lower()
    assert "3 monsters" in extra


def test_holdout_stems_not_in_knn():
    from train.holdout import load_holdout_stems
    from train.wad_critic import build_taste_pack

    stems = load_holdout_stems(ROOT)
    assert "simple" in stems and "proto_two_rooms" in stems
    records, model = build_taste_pack(root=ROOT, use_ollama=False)
    blob = " ".join(
        f"{ex.get('id')} {ex.get('title')}" for ex in model.get("examples") or []
    ).lower()
    ids = " ".join(r.id for r in records).lower()
    for stem in stems:
        assert f"wad:{stem}" not in blob
        assert f"wad:{stem}" not in ids
        assert f" {stem} " not in f" {blob} "


def test_repaired_maps_stay_under_pass():
    from train.verified import ROOT as src_root
    from train.wad_repair import rescore_repairs

    rows = rescore_repairs(src_root)
    assert {row["name"] for row in rows} >= {"proto_techbase_v1", "brine_pump_station"}
    for row in rows:
        assert row["under_pass"]
        assert row["after"] < 3.5
        assert row["before"] < 3.5


def test_repair_adds_monsters_and_textures():
    from train.wad_repair import apply_feedback_repairs

    layout = json.loads(
        (ROOT / "data" / "layouts" / "proto_techbase_v1.json").read_text(encoding="utf-8")
    )
    monsters = {"Zombieman", "ShotgunGuy", "Imp", "Demon"}
    n0 = sum(1 for t in layout.get("things") or [] if t.get("type") in monsters)
    walls0 = {r.get("wall_texture") for r in layout.get("rooms") or []}
    repaired = apply_feedback_repairs(
        layout,
        [
            {
                "axis": "fun",
                "severity": "major",
                "evidence": "3 monsters",
                "fix": "Add a combat peak.",
            },
            {
                "axis": "art",
                "severity": "moderate",
                "evidence": "1 wall texture",
                "fix": "Diversify textures.",
            },
            {
                "axis": "design",
                "severity": "major",
                "evidence": "5 sectors",
                "fix": "Add an optional wing.",
            },
        ],
    )
    n1 = sum(1 for t in repaired.get("things") or [] if t.get("type") in monsters)
    walls1 = {r.get("wall_texture") for r in repaired.get("rooms") or []}
    assert n1 > n0
    assert n1 >= 10
    assert len(walls1) >= max(2, len(walls0))
    assert any(r.get("id") == "critic_wing" for r in repaired.get("rooms") or [])


def test_stage2_prompt_includes_feedback():
    from pipeline import stage2_layout

    captured: dict[str, str] = {}

    def fake_chat(prompt, model="x", api_base="y"):
        captured["prompt"] = prompt
        return json.dumps({"name": "x", "rooms": [], "things": []})

    orig = stage2_layout._chat
    stage2_layout._chat = fake_chat
    try:
        stage2_layout.brief_to_layout(
            "a small techbase",
            use_few_shot=False,
            use_classic=False,
            use_lessons=True,
            critic_feedback=[
                {
                    "axis": "fun",
                    "severity": "major",
                    "evidence": "3 monsters in 5 sectors",
                    "fix": "Add a second fight after the shotgun.",
                }
            ],
        )
    finally:
        stage2_layout._chat = orig
    prompt = captured.get("prompt") or ""
    assert "3 monsters in 5 sectors" in prompt
    assert "Add a second fight after the shotgun." in prompt
    assert "critic report" in prompt.lower()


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
    test_vote_fallback_praise_is_not_fail()
    test_feedback_cites_this_map_not_analog()
    test_project1_william_training_labels_differ()
    test_hollow_clones_expand_knn()
    test_auto_ollama_falls_back_offline()
    test_failed_full_map_cites_title_comment()
    test_title_matched_pans_drag_trouble()
    test_qwen_notes_do_not_own_headline()
    test_holdout_stems_not_in_knn()
    test_repaired_maps_stay_under_pass()
    test_repair_adds_monsters_and_textures()
    test_stage2_prompt_includes_feedback()
    print("ok")
