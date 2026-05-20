#!/usr/bin/env sh
set -eu

# Docker pulls base image metadata from the host/BuildKit side, before Dockerfile
# build args exist. In local proxy setups, that needs the host loopback address.
DOCKER_CLIENT_PROXY="${DOCKER_CLIENT_PROXY:-http://127.0.0.1:7890}"

export HTTP_PROXY="${DOCKER_CLIENT_PROXY}"
export HTTPS_PROXY="${DOCKER_CLIENT_PROXY}"
export http_proxy="${DOCKER_CLIENT_PROXY}"
export https_proxy="${DOCKER_CLIENT_PROXY}"
export NO_PROXY="${NO_PROXY:-localhost,127.0.0.1,.local}"
export no_proxy="${no_proxy:-localhost,127.0.0.1,.local}"

exec docker compose "$@"
