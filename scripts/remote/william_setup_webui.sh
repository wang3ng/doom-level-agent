#!/usr/bin/env bash
# Install Miniconda (py3.10), A1111 WebUI, and SD 1.5 on william.
set -euo pipefail

SD_ROOT="${HOME}/sd"
WEBUI="${SD_ROOT}/stable-diffusion-webui"
CONDA="${HOME}/miniconda3"
MODEL_DIR="${WEBUI}/models/Stable-diffusion"
MODEL_NAME="v1-5-pruned-emaonly.safetensors"
MODEL_URL="https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/resolve/main/v1-5-pruned-emaonly.safetensors"

mkdir -p "${SD_ROOT}"

if [ ! -x "${CONDA}/bin/conda" ]; then
  echo "installing miniconda…"
  curl -fsSL -o /tmp/miniconda.sh https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
  bash /tmp/miniconda.sh -b -p "${CONDA}"
fi

# shellcheck disable=SC1091
source "${CONDA}/etc/profile.d/conda.sh"

if ! conda env list | grep -qE '^webui\s'; then
  echo "creating conda env webui (python 3.10)…"
  conda create -y -n webui python=3.10 pip
fi

conda activate webui
python -V

if [ ! -d "${WEBUI}/.git" ]; then
  git clone --depth 1 https://github.com/AUTOMATIC1111/stable-diffusion-webui.git "${WEBUI}"
fi

mkdir -p "${MODEL_DIR}"
if [ ! -f "${MODEL_DIR}/${MODEL_NAME}" ]; then
  echo "downloading SD 1.5 checkpoint…"
  curl -L --fail --retry 3 -o "${MODEL_DIR}/${MODEL_NAME}" "${MODEL_URL}"
fi

# First launch installs torch into the conda env when python is on PATH.
cd "${WEBUI}"
cat > webui-user.sh <<'USER'
#!/usr/bin/env bash
# Stability-AI/stablediffusion is gone; fork used by A1111 #17207 / #17213.
export STABLE_DIFFUSION_REPO="https://github.com/w-e-w/stablediffusion.git"
export COMMANDLINE_ARGS="--api --listen --port 7860 --medvram --opt-sdp-attention --skip-torch-cuda-test"
export TORCH_COMMAND="pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121"
USER
chmod +x webui-user.sh

# Pre-install torch so the first start is shorter.
python - <<'PY'
import importlib.util
import subprocess
import sys
if importlib.util.find_spec("torch") is None:
    subprocess.check_call([
        sys.executable, "-m", "pip", "install",
        "torch", "torchvision",
        "--index-url", "https://download.pytorch.org/whl/cu121",
    ])
import torch
print("torch", torch.__version__, "cuda", torch.cuda.is_available())
PY

# Install webui requirements (may take a while).
python -m pip install -r requirements_versions.txt || python -m pip install -r requirements.txt

# webui.sh creates its own venv on first start; seed CLIP there too if present.
if [ -x "${WEBUI}/venv/bin/pip" ]; then
  "${WEBUI}/venv/bin/pip" install -U 'setuptools<81' packaging wheel
  "${WEBUI}/venv/bin/pip" install --no-build-isolation \
    https://github.com/openai/CLIP/archive/d50d76daa670286dd6cacf3bcd80b5e4823fc8e1.zip
  # CPU-only xformers wheels break txt2img; prefer --opt-sdp-attention.
  "${WEBUI}/venv/bin/pip" uninstall -y xformers || true
fi

echo "setup done: ${WEBUI}"
echo "start with: bash ~/sd/start_webui.sh"
