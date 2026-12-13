"""VLM critic via Ollama multimodal on william (falls back to unavailable)."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
DEFAULT_VLM = os.environ.get("VLM_MODEL", "qwen2.5vl:7b")


def _encode_image(path: Path) -> str | None:
    try:
        return base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


def critique_screenshots(
    screenshot_paths: list[Path],
    brief: str,
    *,
    model: str = DEFAULT_VLM,
    api_base: str = DEFAULT_API,
    timeout: float = 120.0,
) -> dict[str, Any]:
    paths = [Path(p) for p in screenshot_paths if Path(p).exists()]
    if not paths:
        return {
            "status": "unavailable",
            "brief": brief,
            "n_shots": 0,
            "scores": {"style_alignment": None, "readability": None, "combat_clarity": None},
            "notes": "no screenshots",
        }

    images = []
    for path in paths[:4]:
        b64 = _encode_image(path)
        if b64:
            images.append(b64)
    if not images:
        return {
            "status": "unavailable",
            "brief": brief,
            "n_shots": len(paths),
            "scores": {"style_alignment": None, "readability": None, "combat_clarity": None},
            "notes": "could not read image bytes",
        }

    prompt = (
        "You critique Doom level screenshots for a design brief.\n"
        f"Brief: {brief}\n"
        "Return JSON only with keys style_alignment, readability, combat_clarity "
        "(each 0-5 or null) and notes (short string)."
    )
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": images,
            }
        ],
        "options": {"temperature": 0.2},
    }
    url = api_base.rstrip("/") + "/api/chat"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        raw = payload.get("message", {}).get("content") or "{}"
        data = json.loads(raw) if isinstance(raw, str) else raw
        scores = {
            "style_alignment": data.get("style_alignment"),
            "readability": data.get("readability"),
            "combat_clarity": data.get("combat_clarity"),
        }
        return {
            "status": "ok",
            "brief": brief,
            "n_shots": len(paths),
            "model": model,
            "scores": scores,
            "notes": data.get("notes") or "",
        }
    except (OSError, urllib.error.URLError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return {
            "status": "unavailable",
            "brief": brief,
            "n_shots": len(paths),
            "scores": {"style_alignment": None, "readability": None, "combat_clarity": None},
            "notes": f"vlm failed: {type(exc).__name__}: {exc}"[:200],
        }
