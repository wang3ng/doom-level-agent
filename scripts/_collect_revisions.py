"""Collect four greedy revisions from the trained generator."""
import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
from baseline_inputs import OUT, save
from critic.layers import layered_metrics
from critic.layers import repair_faults
from pipeline.repair_context import build_revise_prompt
from train.briefs import HOLDOUT
from train.fit_lora import _complete, load_generator
from train.graph import coerce_graph, expand_graph
from train.teacher import coerce_layout
from train.teacher import parse_json_object

ADAPTER = Path("data/train/graph/generator")


def main():
    source = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    path = OUT / "revisions.json"
    data = {"reviser": "data/train/graph/generator", "base": "Qwen/Qwen3-0.6B",
            "temperature": 0.0, "attempts": 4, "prompt": "repair_revise.md", "revisions": {}}
    tok, model = load_generator(ADAPTER)
    for key, text in HOLDOUT:
        print(f"revise {key}", flush=True)
        try:
            current = expand_graph(coerce_graph(source["outputs"][key]), name="graph")
        except Exception as exc:
            data["revisions"][key] = {"error": type(exc).__name__, "patches": []}
            save(path, data)
            continue
        patches = []
        for _ in range(4):
            metrics = layered_metrics(current)
            faults = repair_faults(metrics)
            if not faults:
                break
            prompt = build_revise_prompt(current, text, faults[0], metrics=metrics) + "\nLayout:\n"
            try:
                raw = _complete(ADAPTER, prompt, max_new=800, sample=False, temperature=0.0, tok=tok, model=model)
                patch = parse_json_object(raw)
                if not isinstance(patch, dict) or "rooms" not in patch:
                    raise ValueError("patch has no rooms")
                current = patch if patch["rooms"] and "x" in patch["rooms"][0] else expand_graph(coerce_graph(patch), name="graph")
                current = coerce_layout(current)
                patches.append(current)
            except Exception as exc:
                patches.append({"error": f"{type(exc).__name__}:{exc}"[:240]})
                break
        data["revisions"][key] = {"patches": patches}
        save(path, data)
        print(f"  patches {len(patches)}", flush=True)
    print(f"Saved {path}", flush=True)

if __name__ == "__main__":
    main()
