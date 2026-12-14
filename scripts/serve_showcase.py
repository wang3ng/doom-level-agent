#!/usr/bin/env python3
"""Static showcase server plus POST /api/generate for typed prompts."""

from __future__ import annotations

import json
import site
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
sys.path.insert(0, site.getusersitepackages())
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from demo_level import DEFAULT_ATTEMPTS, build_playable  # noqa: E402
from pipeline.stage1_image import generate_concept_image  # noqa: E402
from pipeline.stage3_build import build_map  # noqa: E402


def _concept(prompt: str) -> tuple[str, bool]:
    path = generate_concept_image(prompt, WEB / "maps" / "prompt-concept.png")
    rel = path.relative_to(WEB).as_posix()
    return rel, path.suffix.lower() == ".svg"


def _generate(prompt: str, *, attempts: int = DEFAULT_ATTEMPTS) -> dict:
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("prompt is empty")
    with ThreadPoolExecutor(max_workers=1) as pool:
        art = pool.submit(_concept, prompt)
        result = build_playable(prompt, attempts=attempts)
        concept, concept_stub = art.result()
    if not result["grader"]["playable_ok"]:
        raise RuntimeError("grader refused: map is not playable after rebuild attempts")
    out = WEB / "maps" / "prompt.wad"
    out.parent.mkdir(parents=True, exist_ok=True)
    build_map(result["layout"], out)
    grade = result["grader"]
    return {
        "ok": True,
        "source": result["source"],
        "wad": "maps/prompt.wad",
        "id": "prompt",
        "prompt": result["prompt"],
        "attempt": result["attempt"],
        "attempts": result["attempts"],
        "repairs": result.get("repairs") or [],
        "history": result.get("history") or [],
        "grader": {
            "playable": grade["playable_ok"],
            "trajectory": grade["trajectory"],
            "design": grade["design"],
            "headline": grade["headline"],
            "n_pass": grade["n_pass"],
            "n_checks": grade["n_checks"],
            "checks": grade["checks"],
            "check_order": grade["check_order"],
            "failed_checks": grade.get("failed_checks") or [],
        },
        "graph": result["graph"],
        "concept": concept,
        "concept_stub": concept_stub,
    }


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".js": "text/javascript",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self):
        if urlparse(self.path).path == "/api/generate":
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            return
        self.send_error(404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/generate":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
            attempts = int(body.get("attempts") or DEFAULT_ATTEMPTS)
            result = _generate(str(body.get("prompt") or ""), attempts=max(1, min(attempts, 16)))
            payload = json.dumps(result).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except Exception as exc:
            traceback.print_exc()
            err = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    port = 8765
    if len(sys.argv) > 1:
        port = int(sys.argv[1])
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"showcase http://127.0.0.1:{port}/  (typed prompts → POST /api/generate)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
