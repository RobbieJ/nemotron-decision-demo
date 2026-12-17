#!/usr/bin/env bash
# Serve NVIDIA Nemotron 3.5 Decision (8B) with vLLM, per the Hugging Face model card.
# NVFP4 (default) needs a Blackwell GPU: DGX Spark (GB10), RTX PRO 6000, B200...
# BF16 runs on Ampere and newer (~17 GB weights):  VARIANT=bf16 ./serve_vllm.sh
# The image tag is published for amd64 and arm64, so it runs on DGX Spark.
#
# Options (env vars):
#   VARIANT=nvfp4|bf16                     default nvfp4
#   PORT=8000                              host port (bound to 127.0.0.1)
#   MAX_LEN=32768                          per-read token limit (+1 for readout; up to 131073)
#   LAYOUT=state_sees_no_questions         server-wide throughput mode (default: accuracy mode)
#   BATCH_INVARIANT=1                      reproducible scores across batch sizes (can cost throughput)
set -euo pipefail

VARIANT="${VARIANT:-nvfp4}"
PORT="${PORT:-8000}"
MAX_LEN="${MAX_LEN:-32768}"
IMAGE="vllm/vllm-openai:nemotron-3.5-decision-8b"

case "$VARIANT" in
  nvfp4) MODEL="nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4"; EXTRA=() ;;
  bf16)  MODEL="nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16";  EXTRA=(--dtype bfloat16) ;;
  *) echo "VARIANT must be nvfp4 or bf16" >&2; exit 1 ;;
esac

if [[ -n "${LAYOUT:-}" ]]; then EXTRA+=(--hf-overrides.decision_attention_layout "$LAYOUT"); fi
ENVS=()
if [[ "${BATCH_INVARIANT:-0}" == "1" ]]; then ENVS+=(-e VLLM_BATCH_INVARIANT=1); fi
if [[ -n "${HF_TOKEN:-}" ]]; then ENVS+=(-e HF_TOKEN); fi
# Reuse your Hugging Face cache so the weights download once.
CACHE=(-v "${HF_HOME:-$HOME/.cache/huggingface}:/root/.cache/huggingface")

echo "Serving $MODEL on http://127.0.0.1:$PORT/v1/systemone"
exec docker run --rm --gpus all --shm-size=1g -p "127.0.0.1:${PORT}:8000" \
  ${ENVS[@]+"${ENVS[@]}"} "${CACHE[@]}" \
  "$IMAGE" \
  "$MODEL" \
  --host 0.0.0.0 --port 8000 \
  --max-model-len "$MAX_LEN" --max-num-batched-tokens "$MAX_LEN" \
  ${EXTRA[@]+"${EXTRA[@]}"}
