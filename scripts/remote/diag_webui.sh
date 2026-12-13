#!/usr/bin/env bash
set -euo pipefail
echo "=== webui-user.sh ==="
cat "${HOME}/sd/stable-diffusion-webui/webui-user.sh"
echo "=== pid args ==="
if [ -f "${HOME}/sd/webui.pid" ]; then
  ps -p "$(cat "${HOME}/sd/webui.pid")" -o args= || true
fi
echo "=== log lines ==="
grep -E 'Launching|Applying attention|opt-sdp|xformers' "${HOME}/sd/webui.log" | tail -30 || true
