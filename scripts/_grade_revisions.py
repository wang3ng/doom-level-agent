import json, sys
sys.path[:0] = ["scripts", "src"]
import compare_baselines as cb
from train.teacher import coerce_layout
from baseline_inputs import OUT, save

def realize_flat(raw):
    if raw is None:
        return None, "unparsed"
    try:
        return coerce_layout(raw), None
    except (ValueError, KeyError, TypeError) as exc:
        return None, type(exc).__name__

frozen = {arm: json.loads((OUT / f"{arm}.json").read_text(encoding="utf-8")) for arm in ("graph", "flat")}
revisions = json.loads((OUT / "revisions.json").read_text(encoding="utf-8"))
report = {"protocol": {
    "repair": "up to 4 greedy patches from the trained generator; freeform keeps the last parsed patch; structured accepts a patch only when the repair loop clears the fault",
    "note": "hold_vault patch did not parse; hold_intake stopped after 2 patches when the GPU ran out of memory",
}, "rows": []}
for key, text in cb.HOLDOUT:
    layout, error = cb.realize(frozen["graph"]["outputs"][key], "graph", text)
    flat_layout, flat_error = realize_flat(frozen["flat"]["outputs"][key])
    patches = revisions["revisions"][key]["patches"]
    valid = [item for item in patches if isinstance(item, dict) and "error" not in item]
    structured_layout, structured_error = cb._structured(layout, patches, text, error)
    arms = {
        "rules": cb.grade(cb.template(text), text, None),
        "flat": cb.grade(flat_layout, text, flat_error),
        "graph": cb.grade(layout, text, error),
        "freeform": cb.grade(valid[-1] if valid else layout, text, error if not valid else None),
        "structured": cb.grade(structured_layout, text, structured_error),
    }
    report["rows"].append({"brief_id": key, "arms": {k: {kk: vv for kk, vv in v.items() if kk != "prompt"} for k, v in arms.items()}})
    print(key, {k: (int(v["playable"]), int(v["verified"]), v["headline"]) for k, v in arms.items()})
report["summary"] = {arm: cb._summary(report, arm) for arm in ("rules", "flat", "graph", "freeform", "structured")}
save(OUT / "baseline_report.json", report)
print(json.dumps(report["summary"], indent=2))
