#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 <image-tag> <build-context>" >&2
  exit 2
fi

image_tag="$1"
build_context="$2"
retry_delay_seconds="${DOCKER_BUILD_RETRY_DELAY_SECONDS:-15}"
max_attempts=3

for ((attempt = 1; attempt <= max_attempts; attempt++)); do
  if docker build --tag "$image_tag" "$build_context"; then
    exit 0
  fi

  if ((attempt < max_attempts)); then
    delay=$((retry_delay_seconds * attempt))
    echo "Docker build failed; retrying in ${delay}s (attempt ${attempt}/${max_attempts})." >&2
    sleep "$delay"
  fi
done

echo "Docker build failed after ${max_attempts} attempts: ${image_tag}" >&2
exit 1
