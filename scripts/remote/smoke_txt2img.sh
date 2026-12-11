#!/usr/bin/env bash
set -euo pipefail
PAYLOAD=$(mktemp)
OUT=$(mktemp)
cat >"${PAYLOAD}" <<'JSON'
{"prompt":"doom techbase corridor, industrial","negative_prompt":"blurry","steps":12,"width":512,"height":512,"cfg_scale":5,"sampler_name":"Euler a","batch_size":1,"n_iter":1,"save_images":false,"send_images":true}
JSON
code=$(curl -sS -o "${OUT}" -w "%{http_code}" -H "Content-Type: application/json" -d @"${PAYLOAD}" http://127.0.0.1:7860/sdapi/v1/txt2img)
echo "http ${code}"
python3 - <<PY
import json
from pathlib import Path
p=Path("${OUT}")
raw=p.read_text(encoding="utf-8", errors="replace")
print("bytes", len(raw))
try:
    d=json.loads(raw)
except Exception as e:
    print("not json", e, raw[:300])
    raise SystemExit(1)
imgs=d.get("images") or []
print("images", len(imgs), "keys", list(d.keys()))
for k in ("error", "errors", "detail", "body", "info"):
    if d.get(k) is not None:
        print(k, str(d[k])[:1200])
PY
echo "--- log ---"
tail -n 30 "${HOME}/sd/webui.log" || true
rm -f "${PAYLOAD}" "${OUT}"
