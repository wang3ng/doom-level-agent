"""Talk to local Ollama on william. Prefer a Qwen tag that fits the 6 GB GPU."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

DEFAULT_API = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
DEFAULT_LAYOUT = os.environ.get("LAYOUT_MODEL", "qwen3-coder:30b")
DEFAULT_CRITIC = os.environ.get("CRITIC_MODEL")

# Prefer smaller Qwen instruct tags on the RTX 3060 6 GB; fall back to the
# layout coder already pulled on william.
PREFERRED_QWEN = (
    "qwen2.5:7b",
    "qwen2.5-coder:7b",
    "qwen2.5:7b-instruct",
    "qwen3:8b",
    "qwen2.5:3b",
    "qwen2.5-coder:3b",
    "qwen2:7b",
    "qwen3-coder:30b",
    "qwen3-coder",
    "qwen2.5-coder:14b",
    "qwen2.5:14b",
)


def _get(url: str, timeout: float) -> Any:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ollama_reachable(api_base: str = DEFAULT_API, timeout: float = 1.5) -> bool:
    try:
        _get(api_base.rstrip("/") + "/api/tags", timeout=timeout)
        return True
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return False


def list_ollama_models(api_base: str = DEFAULT_API, timeout: float = 2.0) -> list[str]:
    try:
        payload = _get(api_base.rstrip("/") + "/api/tags", timeout=timeout)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return []
    names: list[str] = []
    for m in payload.get("models") or []:
        name = m.get("name") or m.get("model")
        if name:
            names.append(str(name))
    return names


def _match(preferred: str, tags: list[str]) -> str | None:
    pref = preferred.lower()
    for t in tags:
        tl = t.lower()
        if tl == pref or tl.startswith(pref + ":") or pref in tl:
            return t
    return None


def pick_critic_model(
    *,
    api_base: str = DEFAULT_API,
    requested: str | None = None,
) -> str:
    """Pick a Qwen (or CRITIC_MODEL) tag. Does not pull new weights."""
    if requested:
        return requested
    if DEFAULT_CRITIC:
        return DEFAULT_CRITIC
    tags = list_ollama_models(api_base)
    if tags:
        for pref in PREFERRED_QWEN:
            hit = _match(pref, tags)
            if hit:
                return hit
        qwen = next((t for t in tags if "qwen" in t.lower()), None)
        if qwen:
            return qwen
        layout_hit = _match(DEFAULT_LAYOUT, tags)
        if layout_hit:
            return layout_hit
        return tags[0]
    return DEFAULT_LAYOUT


def parse_ollama_json(content: Any) -> dict[str, Any]:
    if isinstance(content, dict):
        return content
    text = str(content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)
