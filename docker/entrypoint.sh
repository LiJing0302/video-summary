#!/usr/bin/env sh
set -e

export APP_DATA_DIR="${APP_DATA_DIR:-/data/app_data}"
export MODEL_CACHE_DIR="${MODEL_CACHE_DIR:-/data/model_cache}"
export APP_TMP_DIR="${APP_TMP_DIR:-/tmp/video-copy-analyzer}"

# Keep all runtime writes inside mounted/writable paths so the image can move
# between machines without depending on /root or a host-specific home folder.
export HOME="${CONTAINER_HOME:-$MODEL_CACHE_DIR/home}"
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-$MODEL_CACHE_DIR/xdg}"
export MODELSCOPE_CACHE="${MODELSCOPE_CACHE:-$MODEL_CACHE_DIR/modelscope}"
export HF_HOME="${HF_HOME:-$MODEL_CACHE_DIR/huggingface}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"
export PADDLE_HOME="${PADDLE_HOME:-$MODEL_CACHE_DIR/paddle}"
export PADDLEOCR_HOME="${PADDLEOCR_HOME:-$MODEL_CACHE_DIR/paddleocr}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-$MODEL_CACHE_DIR/matplotlib}"
export NUMBA_CACHE_DIR="${NUMBA_CACHE_DIR:-$MODEL_CACHE_DIR/numba}"
export TMPDIR="$APP_TMP_DIR"

mkdir -p \
  "$APP_DATA_DIR" \
  "$MODEL_CACHE_DIR" \
  "$HOME" \
  "$XDG_CACHE_HOME" \
  "$MODELSCOPE_CACHE" \
  "$HF_HOME" \
  "$HUGGINGFACE_HUB_CACHE" \
  "$PADDLE_HOME" \
  "$PADDLEOCR_HOME" \
  "$MPLCONFIGDIR" \
  "$NUMBA_CACHE_DIR" \
  "$APP_TMP_DIR"

exec "$@"
