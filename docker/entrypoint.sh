#!/usr/bin/env sh
set -e

export APP_DATA_DIR="${APP_DATA_DIR:-/data/app_data}"
export MODEL_CACHE_DIR="${MODEL_CACHE_DIR:-/data/model_cache}"
mkdir -p "$APP_DATA_DIR" "$MODEL_CACHE_DIR"

exec "$@"
