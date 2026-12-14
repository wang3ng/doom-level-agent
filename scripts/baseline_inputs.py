"""Freeze one greedy output per holdout brief; train flat JSON in a separate directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [site.getusersitepackages(), str(ROOT / "src")]

from train.briefs import HOLDOUT
from train.fit_lora import FLAT_PREFIX, GEN_PREFIX, fit, generate_layout, load_generator, pairs

TRAIN = ROOT / "data" / "train" / "graph"
FLAT = TRAIN / "baseline_flat"
OUT = ROOT / "data" / "evals" / "baselines"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def train_flat() -> None:
    from transformers import set_seed

    data = TRAIN / "labeled.jsonl"
    rows = [json.loads(line) for line in data.read_text(encoding="utf-8").splitlines() if line.strip()]
    run = json.loads((TRAIN / "overnight_report.json").read_text(encoding="utf-8"))
    ref = run["generator_round2"]
    examples = pairs(rows, "flat")
    if len(examples) != ref["examples"] or len(examples) != len(pairs(rows, "generator")):
        raise ValueError("Training rows differ from the graph fit")
    if any(p == FLAT_PREFIX.format(text=t) for p, _ in examples for _, t in HOLDOUT):
        raise ValueError("Holdout text present in training examples")
    set_seed(42)
    print(f"Training flat adapter on {len(examples)} matched records", flush=True)
    result = fit(rows, kind="flat", out_dir=FLAT, model_name=run["student"],
                 steps=ref["steps"], max_length=768)
    if result["steps"] != ref["steps"]:
        raise RuntimeError("Incomplete fit")
    save(FLAT / "training.json", dict(result, seed=42, model=run["student"], max_length=768,
                                      labeled_sha256=digest(data)))


def decode(arm: str) -> None:
    folder = FLAT if arm == "flat" else TRAIN / "generator"
    prefix = FLAT_PREFIX if arm == "flat" else GEN_PREFIX
    path = OUT / f"{arm}.json"
    meta = {"adapter_sha256": digest(folder / "adapter_model.safetensors"),
            "prefix": prefix, "max_new_tokens": 800, "sample": False, "briefs": dict(HOLDOUT)}
    if arm == "flat":
        meta["training"] = json.loads((FLAT / "training.json").read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"meta": meta, "outputs": {}}
    if data["meta"] != meta:
        raise ValueError(f"Different inputs for {path}; move previous results before re-running")
    tok, model = load_generator(folder)
    for key, text in HOLDOUT:
        if key not in data["outputs"]:
            print(f"{arm}: {key}", flush=True)
            data["outputs"][key] = generate_layout(folder, text, tok=tok, model=model, prefix=prefix,
                                                    max_new=meta["max_new_tokens"], sample=False)
            save(path, data)
    print(f"Saved {path}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["graph", "train-flat", "flat"])
    phase = parser.parse_args().phase
    if phase == "train-flat":
        train_flat()
    else:
        decode(phase)
