#!/usr/bin/env bash
# Pre-install openai CLIP into the WebUI venv (pkg_resources / build-isolation break).
set -euo pipefail
WEBUI="${HOME}/sd/stable-diffusion-webui"
PY="${WEBUI}/venv/bin/python"
PIP="${WEBUI}/venv/bin/pip"
CLIP_ZIP="https://github.com/openai/CLIP/archive/d50d76daa670286dd6cacf3bcd80b5e4823fc8e1.zip"

"${PIP}" install -U 'setuptools<81' packaging wheel
"${PIP}" install --no-build-isolation "${CLIP_ZIP}"
"${PY}" -c 'import clip; print("clip ok", clip.__file__)'
