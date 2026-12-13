"""Stage 1: concept image from the brief via william's Stable Diffusion WebUI API."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_PROMPT_PREFIX = (
    "doom techbase concept art, muted industrial palette, concrete and rust, "
    "top-down-ish facility moodboard, no text, no watermark, "
)
DEFAULT_NEGATIVE = (
    "blurry, low quality, watermark, text, logo, comic panel, anime, "
    "photo of real people, nsfw"
)


def _webui_url() -> str:
    return os.environ.get("WEBUI_URL", "http://127.0.0.1:7860").rstrip("/")


def _via_ssh() -> bool:
    raw = os.environ.get("WEBUI_VIA_SSH", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _ssh_host() -> str:
    return os.environ.get("WEBUI_SSH_HOST", "william")


def _lora_prefix() -> str:
    """When WEBUI_LORA=1, ask A1111 for the dla_techbase style LoRA."""
    raw = os.environ.get("WEBUI_LORA", "").strip().lower()
    if raw not in {"1", "true", "yes", "on"}:
        return ""
    name = os.environ.get("WEBUI_LORA_NAME", "dla_techbase").strip() or "dla_techbase"
    weight = os.environ.get("WEBUI_LORA_WEIGHT", "0.8").strip() or "0.8"
    return f"<lora:{name}:{weight}> dla_techbase "


def _payload(brief: str, *, steps: int, width: int, height: int, cfg: float) -> dict:
    prompt = f"{_lora_prefix()}{DEFAULT_PROMPT_PREFIX}{brief.strip()}"
    return {
        "prompt": prompt,
        "negative_prompt": DEFAULT_NEGATIVE,
        "steps": steps,
        "width": width,
        "height": height,
        "cfg_scale": cfg,
        "sampler_name": "Euler a",
        "batch_size": 1,
        "n_iter": 1,
        "save_images": False,
        "send_images": True,
    }


def _decode_image(b64: str, out_path: Path) -> Path:
    out_path = Path(out_path)
    if out_path.suffix.lower() == ".svg":
        out_path = out_path.with_suffix(".png")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw = base64.b64decode(b64)
    out_path.write_bytes(raw)
    return out_path


def _txt2img_http(url: str, body: dict, *, timeout: float) -> dict:
    req = urllib.request.Request(
        f"{url}/sdapi/v1/txt2img",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _txt2img_ssh(body: dict, *, timeout: float) -> dict:
    host = _ssh_host()
    url = _webui_url()
    proc = subprocess.run(
        [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=20",
            host,
            "curl",
            "-sS",
            "-H",
            "Content-Type: application/json",
            "-d",
            "@-",
            f"{url}/sdapi/v1/txt2img",
        ],
        input=json.dumps(body).encode("utf-8"),
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"webui ssh curl failed: {err}")
    return json.loads(proc.stdout.decode("utf-8"))


def webui_available(*, timeout: float = 8.0) -> bool:
    """True if the WebUI API answers on william (SSH) or WEBUI_URL."""
    try:
        if _via_ssh():
            host = _ssh_host()
            url = _webui_url()
            proc = subprocess.run(
                [
                    "ssh",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "ConnectTimeout=10",
                    host,
                    "curl",
                    "-sS",
                    "-m",
                    "5",
                    f"{url}/sdapi/v1/sd-models",
                ],
                capture_output=True,
                timeout=timeout,
                check=False,
            )
            return proc.returncode == 0 and bool(proc.stdout.strip())
        req = urllib.request.Request(f"{_webui_url()}/sdapi/v1/sd-models")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (OSError, urllib.error.URLError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return False


def generate_concept_image(
    brief: str,
    out_path: Path,
    *,
    steps: int = 20,
    width: int = 512,
    height: int = 512,
    cfg: float = 6.5,
    timeout: float = 180.0,
    allow_stub: bool = True,
) -> Path:
    """
    Ask william's WebUI for a concept PNG. Falls back to the SVG stub if the API is down
    and allow_stub is True.
    """
    body = _payload(brief, steps=steps, width=width, height=height, cfg=cfg)
    try:
        if _via_ssh():
            result = _txt2img_ssh(body, timeout=timeout)
        else:
            result = _txt2img_http(_webui_url(), body, timeout=timeout)
        images = result.get("images") or []
        if not images:
            err = result.get("error") or result.get("detail") or result.get("errors")
            raise RuntimeError(f"webui returned no images: {err}")
        return _decode_image(images[0], Path(out_path))
    except Exception as exc:
        if not allow_stub:
            raise
        return _write_stub(brief, Path(out_path), reason=str(exc)[:200])


def _write_stub(brief: str, out_path: Path, *, reason: str = "") -> Path:
    """Placeholder until WebUI is up. Writes an SVG moodboard."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    safe = brief.replace("<", "").replace(">", "")[:200]
    note = reason.replace("<", "").replace(">", "")[:160]
    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#1a1510"/>
      <stop offset="100%" stop-color="#5a3a28"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" fill="url(#g)"/>
  <text x="24" y="40" fill="#e8dcc8" font-size="16" font-family="serif">concept stub</text>
  <text x="24" y="80" fill="#c4b49a" font-size="12" font-family="monospace">{safe}</text>
  <text x="24" y="480" fill="#8a7a68" font-size="10" font-family="monospace">{note}</text>
</svg>
"""
    if out_path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        svg_path = out_path.with_suffix(".svg")
    else:
        svg_path = out_path
    svg_path.write_text(svg, encoding="utf-8")
    return svg_path
