"""LoRA fits. Imports of torch happen inside the functions so unit tests stay CPU-only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GEN_PREFIX = (
    "Write a Doom room graph as JSON. Rooms, links, and things only. No coordinates.\n"
    "Brief: {text}\nGraph:\n"
)
FLAT_PREFIX = (
    "Write a Doom layout as JSON. Include rooms with x,y,w,h, connections, and things with x,y.\n"
    "Brief: {text}\nLayout:\n"
)
CRITIC_PREFIX = (
    "Predict the grader scores for this Doom room graph. One JSON object.\n"
    "Brief: {text}\nGraph: {graph}\nScores:\n"
)


def critic_target(row: dict[str, Any]) -> str:
    checks = {name: int(ok) for name, ok in (row.get("trajectory_checks") or {}).items()}
    payload = {
        "playable": row.get("playable", 0),
        "trajectory": row.get("trajectory_score", 0),
        "design": row.get("design_score", 0),
        "headline": row.get("headline", 0),
        "checks": checks,
    }
    return json.dumps(payload, separators=(",", ":"))


def _graph_text(row: dict[str, Any]) -> str | None:
    graph = row.get("graph")
    if not graph and row.get("layout"):
        from train.graph import layout_to_graph

        graph = layout_to_graph(row["layout"])
    if not graph:
        return None
    return json.dumps(graph, separators=(",", ":"))


def pairs(rows: list[dict[str, Any]], kind: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for row in rows:
        if row.get("error"):
            continue
        if kind == "critic":
            if "playable" not in row:
                continue
            blob = _graph_text(row)
            if not blob:
                continue
            prompt = CRITIC_PREFIX.format(text=row.get("text") or "", graph=blob)
            out.append((prompt, prompt + critic_target(row)))
        elif kind in {"generator", "flat"}:
            graph = row.get("graph")
            if row.get("split") != "train" or not row.get("playable_ok") or not graph:
                continue
            target = graph
            prefix = GEN_PREFIX
            if kind == "flat":
                # Use the same records, with their packed coordinates as the training target.
                target = {k: v for k, v in row["layout"].items() if k not in {"brief", "critical_path"}}
                prefix = FLAT_PREFIX
            prompt = prefix.format(text=row.get("text") or "")
            blob = json.dumps(target, separators=(",", ":"))
            out.append((prompt, prompt + blob))
    return out


def fit(
    rows: list[dict[str, Any]],
    *,
    kind: str,
    out_dir: Path,
    model_name: str,
    steps: int,
    max_length: int = 768,
) -> dict[str, Any]:
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    examples = pairs(rows, kind)
    if not examples or steps <= 0:
        return {"kind": kind, "steps": 0, "examples": len(examples), "skipped": True}

    tok = AutoTokenizer.from_pretrained(model_name)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        dtype=torch.bfloat16,
        device_map={"": 0},
    )
    model.config.use_cache = False
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable()
    model = get_peft_model(
        model,
        LoraConfig(
            r=8,
            lora_alpha=16,
            target_modules=["q_proj", "v_proj"],
            task_type=TaskType.CAUSAL_LM,
            bias="none",
        ),
    )
    opt = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=2e-4)
    opt.zero_grad(set_to_none=True)
    model.train()
    step = 0
    seen = 0
    skipped = 0
    last_loss = None
    micro = 0
    while step < steps:
        prompt, full = examples[seen % len(examples)]
        seen += 1
        batch = tok(full, return_tensors="pt", truncation=True, max_length=max_length)
        plen = tok(prompt, return_tensors="pt", truncation=True, max_length=max_length)["input_ids"].shape[1]
        if plen >= batch["input_ids"].shape[1] - 1:
            skipped += 1
            if skipped > len(examples):
                break
            continue
        skipped = 0
        labels = batch["input_ids"].clone()
        labels[0, :plen] = -100
        batch = {k: v.to(model.device) for k, v in batch.items()}
        out = model(**batch, labels=labels.to(model.device))
        (out.loss / 4).backward()
        micro += 1
        last_loss = float(out.loss.detach())
        if micro == 4:
            opt.step()
            opt.zero_grad(set_to_none=True)
            micro = 0
            step += 1
            if step % 10 == 0 or step == 1:
                print(f"{kind} step {step}/{steps} loss {last_loss:.3f}", flush=True)
    if micro:
        opt.step()
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tok.save_pretrained(out_dir)
    del model, opt
    torch.cuda.empty_cache()
    return {"kind": kind, "steps": step, "examples": len(examples), "loss_last": last_loss}


def load_generator(model_dir: Path):
    import torch
    from peft import AutoPeftModelForCausalLM
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoPeftModelForCausalLM.from_pretrained(model_dir, dtype=torch.bfloat16, device_map={"": 0})
    model.eval()
    return tok, model


def _complete(model_dir: Path, prompt: str, *, max_new: int, sample: bool, temperature: float, tok=None, model=None) -> str:
    import torch
    from transformers import StoppingCriteria, StoppingCriteriaList

    if tok is None or model is None:
        tok, model = load_generator(model_dir)
    ids = tok(prompt, return_tensors="pt").to(model.device)
    start = ids["input_ids"].shape[1]

    class _StopWhenObjectCloses(StoppingCriteria):
        def __call__(self, input_ids, scores, **_kwargs):
            if input_ids.shape[1] <= start + 2:
                return False
            text = tok.decode(input_ids[0, start:], skip_special_tokens=True)
            brace = text.find("{")
            if brace < 0:
                return False
            try:
                json.JSONDecoder().raw_decode(text[brace:])
            except json.JSONDecodeError:
                return False
            return True

    kwargs: dict[str, Any] = {
        "max_new_tokens": max_new,
        "do_sample": sample,
        "pad_token_id": tok.pad_token_id,
        "stopping_criteria": StoppingCriteriaList([_StopWhenObjectCloses()]),
    }
    if sample:
        kwargs["temperature"] = temperature
    with torch.no_grad():
        out = model.generate(**ids, **kwargs)
    return tok.decode(out[0][start:], skip_special_tokens=True)


def generate_layout(
    model_dir: Path,
    brief: str,
    *,
    max_new: int = 800,
    sample: bool = False,
    temperature: float = 0.7,
    tok=None,
    model=None,
    prefix: str = GEN_PREFIX,
) -> dict[str, Any] | None:
    from train.teacher import parse_json_object

    text = _complete(
        model_dir,
        prefix.format(text=brief),
        max_new=max_new,
        sample=sample,
        temperature=temperature,
        tok=tok,
        model=model,
    )
    try:
        return parse_json_object(text)
    except (json.JSONDecodeError, ValueError):
        return None


def score_graph(
    model_dir: Path,
    brief: str,
    graph: dict[str, Any],
    *,
    max_new: int = 256,
    tok=None,
    model=None,
) -> dict[str, Any] | None:
    from train.teacher import parse_json_object

    prompt = CRITIC_PREFIX.format(text=brief, graph=json.dumps(graph, separators=(",", ":")))
    text = _complete(model_dir, prompt, max_new=max_new, sample=False, temperature=0.0, tok=tok, model=model)
    try:
        parsed = parse_json_object(text)
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None
