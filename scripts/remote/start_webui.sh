#!/usr/bin/env bash
# Launch A1111 with API on :7860. Unload Ollama first if VRAM is tight.
set -euo pipefail
WEBUI="${HOME}/sd/stable-diffusion-webui"
CONDA="${HOME}/miniconda3"
LOG="${HOME}/sd/webui.log"
PIDFILE="${HOME}/sd/webui.pid"

if [ -f "${PIDFILE}" ] && kill -0 "$(cat "${PIDFILE}")" 2>/dev/null; then
  echo "webui already running pid $(cat "${PIDFILE}")"
  exit 0
fi

# shellcheck disable=SC1091
source "${CONDA}/etc/profile.d/conda.sh"
conda activate webui

# Best-effort: free VRAM held by a local Ollama runner.
if command -v ollama >/dev/null 2>&1; then
  ollama stop qwen2.5-coder:7b-instruct-q4_K_M 2>/dev/null || true
fi

cd "${WEBUI}"
# Stability-AI/stablediffusion is private/removed; use the A1111-endorsed fork.
export STABLE_DIFFUSION_REPO="${STABLE_DIFFUSION_REPO:-https://github.com/w-e-w/stablediffusion.git}"
# Avoid --xformers: pip xformers wheels often lack CUDA and crash txt2img.
export COMMANDLINE_ARGS="--api --listen --port 7860 --medvram --opt-sdp-attention --skip-torch-cuda-test"
nohup bash webui.sh >"${LOG}" 2>&1 &
echo $! >"${PIDFILE}"
echo "started webui pid $(cat "${PIDFILE}") log ${LOG}"
echo "wait until: curl -s http://127.0.0.1:7860/sdapi/v1/sd-models"
