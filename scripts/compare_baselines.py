"""Run the paired holdout comparison. Use --revise once to collect model edits.

Without --revise, replay frozen predictions and patches on CPU with no model.
The gate is evaluated as a filter, separately from any edits to the map.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from baseline_inputs import OUT, save
from critic.layers import CHECKS, KEY_TYPES, _thing_sites, layered_metrics
from pipeline.repair_loop import run_repair
from pipeline.validate import connectivity_ok, validate_layout
from train.briefs import HOLDOUT
from train.fit_lora import _complete
from train.graph import coerce_graph, expand_graph
from train.teacher import parse_json_object
from udmf.writer import layout_to_udmf

REVISER = "Qwen/Qwen3-0.6B"
ARMS = ("rules", "flat", "graph", "freeform", "structured")
SYSTEM = (
    "Edit one Doom map. Return a JSON object containing only changed top-level fields. "
    "For each changed list, include the entire replacement list. Keep room IDs and geometry. "
    "Keep the intended locked door, accessible matching key and exit. "
    "A lock requires its key before passage. Fix the reported problem with minimal changes."
)


def template(text: str) -> dict:
    color = re.search(r"\b(red|yellow|blue)\b", text.lower())
    lock = color.group() if color else "yellow"
    positions = [("start", 0, 0), ("hub", 320, 0), ("key", 320, 320),
                 ("arena", 640, 0), ("exit", 960, 0)]
    return {
        "name": "template", "objective_room": "exit",
        "rooms": [dict(id=role, role=role, x=x, y=y, w=256, h=256, floor_height=0,
                       ceiling_height=128, light=160) for role, x, y in positions],
        "connections": [
            dict(a="start", b="hub", kind="corridor", width=64),
            dict(a="hub", b="key", kind="corridor", width=64),
            dict(a="hub", b="arena", kind="door", lock=lock, width=64),
            dict(a="arena", b="exit", kind="corridor", width=64),
        ],
        "things": [dict(type="Player1Start", x=64, y=128), dict(type="Shotgun", x=128, y=128),
                   dict(type=lock.title() + "Card", x=448, y=448), dict(type="Imp", x=768, y=128),
                   dict(type="ExitSwitch", x=1088, y=128)],
    }


def features(text: str, layout: dict) -> dict[str, bool]:
    """Literal structural requests only. This is not a semantic or visual quality score."""
    text = text.lower()
    rooms = {r["id"]: r for r in layout.get("rooms", [])}
    links = layout.get("connections", [])
    sites = _thing_sites(layout) if rooms else {}
    types = {t["type"] for i, t in enumerate(layout.get("things", [])) if sites.get(i)}
    colors = {KEY_TYPES[t] for t in types if t in KEY_TYPES}
    locks = {c["lock"] for c in links if c.get("lock") and c.get("kind") == "door"}
    wanted = set(re.findall(r"\b(red|yellow|blue)\b", text))
    result = {}
    if "key" in text:
        result["matching_key_and_lock"] = bool(colors & locks & (wanted or colors))
    for role in ("hub", "choke"):
        if role in text:
            result[role] = any(r.get("role") == role for r in rooms.values())
    if "shotgun" in text:
        result["shotgun"] = "Shotgun" in types
    if "exit" in text:
        result["exit"] = "ExitSwitch" in types
    if "lift" in text:
        result["lift"] = any(c["kind"] == "lift" and rooms[c["a"]].get("floor_height", 0)
                              != rooms[c["b"]].get("floor_height", 0) for c in links
                              if c["a"] in rooms and c["b"] in rooms)
    return result


def realize(raw: dict | None, arm: str, brief: str) -> tuple[dict | None, str | None]:
    if raw is None:
        return None, "unparsed"
    try:
        if arm == "graph":
            layout = expand_graph(coerce_graph(raw), name="graph")
        else:
            layout = dict(raw)
            if not layout.get("name"):
                layout["name"] = "flat"
        return layout, None
    except (ValueError, KeyError, TypeError) as exc:
        return None, type(exc).__name__


def gate(layout: dict) -> tuple[bool, str | None]:
    errors = validate_layout(layout)
    if errors:
        return False, "schema:" + errors[0][:220]
    if not connectivity_ok(layout):
        return False, "disconnected"
    try:
        layout_to_udmf(layout)
    except Exception as exc:  # noqa: BLE001
        return False, f"udmf:{type(exc).__name__}:{exc}"[:220]
    return True, None


def grade(layout: dict | None, text: str, error: str | None) -> dict:
    row = {"error": error, "parsed": layout is not None, "schema_ok": False, "playable": False,
           "verified": False, "headline": 0.0, "design": None, "failed": []}
    if layout is None:
        return row
    row["schema_ok"], row["error"] = gate(layout)
    metrics = layered_metrics(layout)
    checks = metrics["trajectory"]["checks"]
    row.update(playable=bool(metrics["playable"]["ok"]),
               verified=bool(metrics["playable"]["ok"]) and all(c["pass"] for c in checks.values()),
               headline=metrics["headline"], design=metrics["design"]["score"],
               failed=[name for name in CHECKS if not checks[name]["pass"]])
    asked = features(text, layout)
    row["prompt_asked"] = len(asked)
    row["prompt_met"] = sum(asked.values())
    return row


def patch_from_model(layout: dict, brief: str, fault: dict, tok, model) -> dict:
    prompt = (f"Brief: {brief}\nFault: {json.dumps(fault, separators=(',', ':'))}\n"
              f"Layout: {json.dumps(layout, separators=(',', ':'))}\nPatch:\n")
    text = _complete(Path("."), prompt, max_new=800, sample=False, temperature=0.0, tok=tok, model=model)
    patch = parse_json_object(text)
    if not isinstance(patch, dict):
        raise ValueError("Patch is not an object")
    out = dict(layout)
    out.update(patch)
    return out


def revise() -> None:
    from train.fit_lora import load_generator

    source = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    path = OUT / "revisions.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"revisions": {}}
    tok, model = load_generator(Path(REVISER))
    for key, text in HOLDOUT:
        if key in data["revisions"]:
            continue
        print(f"revise {key}", flush=True)
        layout, error = realize(source["outputs"][key], "graph", text)
        if error:
            data["revisions"][key] = {"error": error, "patches": []}
        else:
            patches = []
            current = layout
            for _ in range(4):
                metrics = layered_metrics(current)
                if metrics["playable"]["ok"] and all(c["pass"] for c in metrics["trajectory"]["checks"].values()):
                    break
                fault = metrics["playable"]["issues"][0] if not metrics["playable"]["ok"] else next(
                    dict(name=name, detail=c["detail"], code=c["code"]) for name, c in metrics["trajectory"]["checks"].items() if not c["pass"])
                try:
                    current = patch_from_model(current, text, fault, tok, model)
                    patches.append(current)
                except Exception as exc:  # noqa: BLE001
                    patches.append({"error": f"{type(exc).__name__}:{exc}"[:220]})
                    break
            data["revisions"][key] = {"patches": patches}
        save(path, data)
    print(f"Saved {path}", flush=True)


def replay() -> None:
    frozen = {arm: json.loads((OUT / f"{arm}.json").read_text(encoding="utf-8")) for arm in ("graph", "flat")}
    revisions = json.loads((OUT / "revisions.json").read_text(encoding="utf-8"))
    report = {"protocol": {
        "holdout": dict(HOLDOUT),
        "graph_adapter_sha256": frozen["graph"]["meta"]["adapter_sha256"],
        "flat_adapter_sha256": frozen["flat"]["meta"]["adapter_sha256"],
        "flat_training": frozen["flat"]["meta"]["training"],
        "decoding": {"sample": False, "max_new_tokens": 800},
        "repair": {"attempts": 4, "same_patches_for_freeform_and_structured": True,
                   "reviser": REVISER, "temperature": 0.0},
        "rules": "fixed five-room template; lock color parsed from brief, yellow default",
    }, "rows": []}
    for key, text in HOLDOUT:
        layout, error = realize(frozen["graph"]["outputs"][key], "graph", text)
        patches = revisions["revisions"][key]["patches"]
        valid = [item for item in patches if isinstance(item, dict) and "error" not in item]
        rows = {
            "rules": grade(template(text), text, None),
            "flat": grade(*realize(frozen["flat"]["outputs"][key], "flat", text)),
            "graph": grade(layout, text, error),
            "graph_gated": grade(layout if layout and gate(layout)[0] else None, text,
                                 error or (None if layout and gate(layout)[0] else gate(layout)[1])),
            "freeform": grade(valid[-1] if valid else layout, text, error),
            "structured": grade(*_structured(layout, patches, text, error)),
        }
        report["rows"].append({"brief_id": key, "arms": rows})
    report["summary"] = {arm: _summary(report, arm) for arm in
                          ("rules", "flat", "graph", "graph_gated", "freeform", "structured")}
    save(OUT / "baseline_report.json", report)
    print(json.dumps(report["summary"], indent=2))


def _structured(layout, patches, text, error):
    if layout is None:
        return None, error
    current = layout
    for patch in patches:
        if not isinstance(patch, dict) or "error" in patch:
            break
        metrics = layered_metrics(current)
        if metrics["playable"]["ok"] and all(c["pass"] for c in metrics["trajectory"]["checks"].values()):
            break
        def reviser(_layout, _brief, _fault, replacement=patch):
            return replacement
        current, _trace = run_repair(current, text, rounds=1, reviser=reviser, archive=False)
    return current, None


def _summary(report: dict, arm: str) -> dict:
    rows = [row["arms"][arm] for row in report["rows"]]
    n = len(rows)
    asked = sum(row.get("prompt_asked", 0) for row in rows)
    headlines = [row["headline"] for row in rows]
    return {
        "n": n,
        "parsed": sum(row["parsed"] for row in rows),
        "schema_ok": sum(row["schema_ok"] for row in rows),
        "playable": sum(row["playable"] for row in rows),
        "verified": sum(row["verified"] for row in rows),
        "playable_rate": sum(row["playable"] for row in rows) / n,
        "verified_rate": sum(row["verified"] for row in rows) / n,
        "mean_headline": round(sum(headlines) / n, 3),
        "prompt_features_met": None if not asked else round(sum(row.get("prompt_met", 0) for row in rows) / asked, 3),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revise", action="store_true")
    if parser.parse_args().revise:
        revise()
    else:
        replay()
