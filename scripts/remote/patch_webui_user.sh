#!/usr/bin/env bash
# Ensure webui-user.sh points at the public stablediffusion fork.
set -euo pipefail
WEBUI="${HOME}/sd/stable-diffusion-webui"
cat > "${WEBUI}/webui-user.sh" <<'USER'
#!/usr/bin/env bash
export STABLE_DIFFUSION_REPO="https://github.com/w-e-w/stablediffusion.git"
export COMMANDLINE_ARGS="--api --listen --port 7860 --medvram --opt-sdp-attention --skip-torch-cuda-test"
export TORCH_COMMAND="pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121"
USER
chmod +x "${WEBUI}/webui-user.sh"
echo "patched ${WEBUI}/webui-user.sh"
