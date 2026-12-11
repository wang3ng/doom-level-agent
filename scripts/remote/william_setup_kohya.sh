#!/usr/bin/env bash
# Kohya_ss GUI for SD1.5 LoRA on 6GB. Dataset lives under ~/sd/lora_data/.
set -euo pipefail

CONDA="${HOME}/miniconda3"
KOHYA="${HOME}/sd/kohya_ss"
DATA="${HOME}/sd/lora_data/20_dla_techbase"

# shellcheck disable=SC1091
source "${CONDA}/etc/profile.d/conda.sh"
conda activate webui

if [ ! -d "${KOHYA}/.git" ]; then
  git clone --depth 1 https://github.com/bmaltais/kohya_ss.git "${KOHYA}"
fi

cd "${KOHYA}"
python -m pip install -r requirements.txt || true

mkdir -p "${DATA}"
cat > "${DATA}/README.txt" <<'TXT'
Put 30–80 captioned techbase / Doom-like interior stills here.
Each image needs a matching .txt caption that includes the trigger: dla_techbase
Folder name 20_dla_techbase means 20 repeats per image.
Train with kohya_ss GUI (gui.sh) on SD 1.5:
  network dim 32, alpha 16, batch 1, 512, fp16, grad checkpoint, cache latents.
Copy the resulting .safetensors into:
  ~/sd/stable-diffusion-webui/models/Lora/
Then in txt2img add: <lora:yourname:0.8> dla_techbase
TXT

echo "kohya at ${KOHYA}"
echo "dataset folder ${DATA}"
