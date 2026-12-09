"""LoRA updates for a small Qwen critic and a small Qwen generator.

Both adapters sit on the same base. The critic learns the grader label.
The generator learns briefs whose layouts passed the hull and every trajectory check.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from train.synthesize import compact_layout

DEFAULT_MODEL = "Qwen/Qwen3-0.6B"


def _pairs(rows: list[dict[str, Any]], kind: str) -> list[tuple[str, str]]:
    from train.label_record import generator_ok

    pairs: list[tuple[str, str]] = []
    for row in rows:
        if row.get("split") != "train":
            continue
        layout_txt = json.dumps(compact_layout(row["layout"]), separators=(",", ":"))
        if kind == "generator":
            if not generator_ok(row):
                continue
            prompt = f"Brief: {row['brief_text']}\nLayout JSON:\n"
            completion = layout_txt
        else:
            scores = {
                "playable": row["playable"],
                "trajectory_pass": row["trajectory_pass"],
                "bands": row["bands"],
                "headline": row["headline"],
            }
            prompt = f"Layout JSON:\n{layout_txt}\nScores JSON:\n"
            completion = json.dumps(scores, separators=(",", ":"))
        pairs.append((prompt, completion))
    return pairs


def _encode(tokenizer, prompt: str, completion: str, max_length: int) -> tuple[list[int], list[int]]:
    prompt_ids = tokenizer(prompt, add_special_tokens=False).input_ids
    eos = tokenizer.eos_token or ""
    comp_ids = tokenizer(completion + eos, add_special_tokens=False).input_ids
    room = max_length - len(prompt_ids)
    if room < 32:
        prompt_ids = prompt_ids[: max_length // 2]
        room = max_length - len(prompt_ids)
    comp_ids = comp_ids[:room]
    return prompt_ids + comp_ids, [-100] * len(prompt_ids) + comp_ids


def fit_adapter(
    rows: list[dict[str, Any]],
    *,
    kind: str,
    out_dir: Path,
    steps: int,
    max_length: int = 640,
    model_name: str = DEFAULT_MODEL,
    lr: float = 1e-4,
) -> dict[str, Any]:
    import torch
    from peft import LoraConfig, get_peft_model
    from torch.utils.data import DataLoader, Dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer

    pairs = _pairs(rows, kind)
    if not pairs:
        return {"kind": kind, "steps": 0, "pairs": 0, "status": "no_pairs"}
    if steps <= 0:
        return {"kind": kind, "steps": 0, "pairs": len(pairs), "status": "skipped"}

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        dtype=torch.float32,
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False
    model = get_peft_model(
        model,
        LoraConfig(
            r=4,
            lora_alpha=8,
            lora_dropout=0.0,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "v_proj"],
        ),
    )
    model.gradient_checkpointing_enable()
    if hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()

    class _Pairs(Dataset):
        def __len__(self) -> int:
            return len(pairs)

        def __getitem__(self, idx: int) -> dict[str, list[int]]:
            ids, labels = _encode(tokenizer, pairs[idx][0], pairs[idx][1], max_length)
            return {"input_ids": ids, "labels": labels}

    def _collate(batch: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        width = max(len(item["input_ids"]) for item in batch)
        pad_id = tokenizer.pad_token_id
        input_ids = []
        labels = []
        attn = []
        for item in batch:
            pad = width - len(item["input_ids"])
            input_ids.append(item["input_ids"] + [pad_id] * pad)
            labels.append(item["labels"] + [-100] * pad)
            attn.append([1] * len(item["input_ids"]) + [0] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
        }

    loader = DataLoader(_Pairs(), batch_size=1, shuffle=True, collate_fn=_collate)
    optim = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=lr)
    model.train()
    losses: list[float] = []
    step = 0
    while step < steps:
        for batch in loader:
            optim.zero_grad(set_to_none=True)
            loss = model(**batch).loss
            loss.backward()
            optim.step()
            losses.append(float(loss.detach()))
            step += 1
            print(f"{kind} step {step}/{steps} loss {losses[-1]:.4f}", flush=True)
            if step % 40 == 0 or step >= steps:
                out_dir.mkdir(parents=True, exist_ok=True)
                model.save_pretrained(out_dir)
                tokenizer.save_pretrained(out_dir)
            if step >= steps:
                break
    del model, optim, loader
    import gc
    gc.collect()
    return {
        "kind": kind,
        "steps": step,
        "pairs": len(pairs),
        "loss_first": round(losses[0], 4) if losses else None,
        "loss_last": round(losses[-1], 4) if losses else None,
        "out_dir": str(out_dir),
        "status": "ok",
    }
