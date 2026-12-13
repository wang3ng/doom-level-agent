#!/usr/bin/env bash
# Train SD1.5 LoRA dla_techbase with kohya_ss on william (6GB).
# Requires captioned images in ~/sd/lora_data/20_dla_techbase/
set -euo pipefail

CONDA="${HOME}/miniconda3"
KOHYA="${HOME}/sd/kohya_ss"
DATA="${HOME}/sd/lora_data/20_dla_techbase"
OUT="${HOME}/sd/lora_out"
WEBUI_LORA="${HOME}/sd/stable-diffusion-webui/models/Lora"
BASE="${HOME}/sd/stable-diffusion-webui/models/Stable-diffusion/v1-5-pruned-emaonly.safetensors"

# shellcheck disable=SC1091
source "${CONDA}/etc/profile.d/conda.sh"
conda activate webui

if [ ! -d "${KOHYA}" ]; then
  echo "run william_setup_kohya.sh first" >&2
  exit 1
fi
if [ ! -f "${BASE}" ]; then
  echo "missing SD1.5 checkpoint ${BASE}" >&2
  exit 1
fi
n_img=$(find "${DATA}" -maxdepth 1 \( -name '*.png' -o -name '*.jpg' -o -name '*.jpeg' -o -name '*.webp' \) | wc -l)
if [ "${n_img}" -lt 10 ]; then
  echo "need >=10 captioned images in ${DATA} (found ${n_img})" >&2
  exit 1
fi

mkdir -p "${OUT}" "${WEBUI_LORA}"
cd "${KOHYA}"

# Prefer sd-scripts train_network if present; else print GUI hint.
TRAIN_PY=""
if [ -f "sd-scripts/train_network.py" ]; then
  TRAIN_PY="sd-scripts/train_network.py"
elif [ -f "train_network.py" ]; then
  TRAIN_PY="train_network.py"
fi

if [ -z "${TRAIN_PY}" ]; then
  echo "kohya train_network.py not found — open GUI: bash ${KOHYA}/gui.sh"
  echo "Settings: SD1.5, dim 32, alpha 16, batch 1, 512, fp16, grad checkpoint, cache latents"
  echo "Dataset: ${DATA}"
  exit 0
fi

python "${TRAIN_PY}" \
  --pretrained_model_name_or_path="${BASE}" \
  --train_data_dir="${HOME}/sd/lora_data" \
  --output_dir="${OUT}" \
  --output_name="dla_techbase" \
  --network_module=networks.lora \
  --network_dim=32 \
  --network_alpha=16 \
  --resolution=512 \
  --train_batch_size=1 \
  --mixed_precision=fp16 \
  --save_precision=fp16 \
  --gradient_checkpointing \
  --cache_latents \
  --max_train_epochs=10 \
  --learning_rate=1e-4 \
  --optimizer_type=AdamW8bit \
  --caption_extension=.txt \
  --shuffle_caption \
  --seed=42 || {
    echo "CLI train failed — use kohya GUI instead: bash ${KOHYA}/gui.sh" >&2
    exit 1
  }

cp -f "${OUT}/dla_techbase.safetensors" "${WEBUI_LORA}/" 2>/dev/null \
  || cp -f "${OUT}"/*.safetensors "${WEBUI_LORA}/" || true
echo "LoRA copied toward ${WEBUI_LORA}"
echo "Set WEBUI_LORA=1 on the client PC when calling concept_image.py"
