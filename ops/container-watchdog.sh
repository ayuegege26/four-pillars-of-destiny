#!/usr/bin/env bash
# Keeps the production container available after Docker or application failures.
set -euo pipefail

APP_DIR="${GUANXIANG_APP_DIR:-/vol2/projects/guanxiang-bazi/app}"
CONTAINER_NAME="${GUANXIANG_CONTAINER_NAME:-guanxiang-bazi}"
EMBEDDING_CONTAINER_NAME="${GUANXIANG_EMBEDDING_CONTAINER_NAME:-guanxiang-bazi-embedding}"
DOCKER_BIN="${DOCKER_BIN:-docker}"
DEPLOY_ROOT="${GUANXIANG_DEPLOY_ROOT:-$(dirname "$APP_DIR")}"

# Compose's defaults are development-relative. Production recovery must always
# use the established persistent database and the out-of-image secrets file.
export GUANXIANG_DATA_DIR="${GUANXIANG_DATA_DIR:-$DEPLOY_ROOT/runtime-data}"
export GUANXIANG_RUNTIME_ENV="${GUANXIANG_RUNTIME_ENV:-$DEPLOY_ROOT/runtime.env}"
export GUANXIANG_PORT="${GUANXIANG_PORT:-8780}"
export GUANXIANG_MODEL_CACHE_DIR="${GUANXIANG_MODEL_CACHE_DIR:-$DEPLOY_ROOT/runtime-model-cache}"
export GUANXIANG_EMBEDDING_ENV="${GUANXIANG_EMBEDDING_ENV:-$DEPLOY_ROOT/embedding.env}"

cd "$APP_DIR"

semantic_enabled() {
  grep -Eq '^GUANXIANG_SEMANTIC_ENABLED[[:space:]]*=[[:space:]]*true[[:space:]]*(#.*)?$' "$GUANXIANG_RUNTIME_ENV"
}

ensure_started() {
  if [ ! -f "$GUANXIANG_RUNTIME_ENV" ]; then
    echo "[$(date -Is)] runtime environment file is missing: $GUANXIANG_RUNTIME_ENV" >&2
    return 1
  fi
  if [ ! -f "$GUANXIANG_DATA_DIR/observatory.db" ]; then
    echo "[$(date -Is)] production database is missing: $GUANXIANG_DATA_DIR/observatory.db" >&2
    return 1
  fi
  local profiles=()
  if semantic_enabled; then
    if [ ! -f "$GUANXIANG_EMBEDDING_ENV" ]; then
      echo "[$(date -Is)] embedding environment file is missing: $GUANXIANG_EMBEDDING_ENV" >&2
      return 1
    fi
    profiles=(--profile semantic)
  fi
  "$DOCKER_BIN" compose --project-name guanxiang-bazi "${profiles[@]}" up -d --no-build
}

required_containers=("$CONTAINER_NAME")
if semantic_enabled; then
  required_containers+=("$EMBEDDING_CONTAINER_NAME")
fi

for container in "${required_containers[@]}"; do
  if ! "$DOCKER_BIN" container inspect "$container" >/dev/null 2>&1; then
    echo "[$(date -Is)] $container is absent; reconciling Compose services"
    ensure_started
    exit 0
  fi

  status="$("$DOCKER_BIN" inspect --format '{{.State.Status}}' "$container")"
  if [ "$status" != "running" ]; then
    echo "[$(date -Is)] $container state is $status; reconciling Compose services"
    ensure_started
    exit 0
  fi

  health="$("$DOCKER_BIN" inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$container")"
  if [ "$health" = "unhealthy" ]; then
    echo "[$(date -Is)] $container is unhealthy; restarting it"
    "$DOCKER_BIN" restart "$container" >/dev/null
  fi
done
