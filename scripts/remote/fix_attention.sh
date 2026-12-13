#!/usr/bin/env bash
# Drop broken CPU-only xformers so WebUI falls back to SDP / doggettx.
set -euo pipefail
WEBUI="${HOME}/sd/stable-diffusion-webui"
PIP="${WEBUI}/venv/bin/pip"
bash "${HOME}/sd/stop_webui.sh" || true
"${PIP}" uninstall -y xformers || true
# Prefer SDP; keep medvram for 6GB.
export STABLE_DIFFUSION_REPO="${STABLE_DIFFUSION_REPO:-https://github.com/w-e-w/stablediffusion.git}"
bash "${HOME}/sd/patch_webui_user.sh"
bash "${HOME}/sd/start_webui.sh"
echo "waiting for API…"
for i in $(seq 1 60); do
  if curl -sf http://127.0.0.1:7860/sdapi/v1/sd-models >/dev/null; then
    echo "api up after ${i}s"
    exit 0
  fi
  sleep 2
done
echo "api not up yet; see ~/sd/webui.log"
exit 1
