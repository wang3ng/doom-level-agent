#!/usr/bin/env bash
set -euo pipefail
PIDFILE="${HOME}/sd/webui.pid"
if [ -f "${PIDFILE}" ]; then
  pid="$(cat "${PIDFILE}")"
  if kill -0 "${pid}" 2>/dev/null; then
    kill "${pid}" || true
    sleep 2
    kill -9 "${pid}" 2>/dev/null || true
    echo "stopped ${pid}"
  fi
  rm -f "${PIDFILE}"
fi
pkill -f "stable-diffusion-webui/launch.py" 2>/dev/null || true
