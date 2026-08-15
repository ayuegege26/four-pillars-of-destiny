#!/usr/bin/env bash
# Read-only production readiness check. It never prints secret values.
set -euo pipefail

APP_DIR="${1:-/vol2/projects/guanxiang-bazi/app}"
DEPLOY_ROOT="$(dirname "$APP_DIR")"
DATA_DIR="$DEPLOY_ROOT/runtime-data"
RUNTIME_ENV="$DEPLOY_ROOT/runtime.env"
EMBEDDING_ENV="${GUANXIANG_EMBEDDING_ENV:-$DEPLOY_ROOT/embedding.env}"
CONTAINER_NAME="${GUANXIANG_CONTAINER_NAME:-guanxiang-bazi}"
PORT="${GUANXIANG_PORT:-8780}"

failures=0

check() {
  local label="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    printf 'OK   %s\n' "$label"
  else
    printf 'FAIL %s\n' "$label" >&2
    failures=$((failures + 1))
  fi
}

check "application directory: $APP_DIR" test -f "$APP_DIR/docker-compose.yml"
check "runtime environment file" test -f "$RUNTIME_ENV"
check "persistent database" test -s "$DATA_DIR/observatory.db"
check "Docker Compose v2" docker compose version

if command -v systemctl >/dev/null 2>&1; then
  check "Docker enabled at boot" systemctl is-enabled docker.service
  check "bootstrap enabled at boot" systemctl is-enabled guanxiang-bazi-bootstrap.service
  check "watchdog timer enabled" systemctl is-enabled guanxiang-bazi-watchdog.timer
else
  printf 'INFO systemd unavailable; confirm NAS scheduled boot and one-minute watchdog tasks manually.\n'
fi

check "container exists" docker container inspect "$CONTAINER_NAME"
check "container is running" sh -c "[ \"\$(docker inspect --format '{{.State.Status}}' '$CONTAINER_NAME' 2>/dev/null)\" = running ]"
check "restart policy is unless-stopped" sh -c "[ \"\$(docker inspect --format '{{.HostConfig.RestartPolicy.Name}}' '$CONTAINER_NAME' 2>/dev/null)\" = unless-stopped ]"
check "health endpoint" curl -fsS --max-time 5 "http://127.0.0.1:$PORT/api/health"

if grep -Eq '^GUANXIANG_SEMANTIC_ENABLED[[:space:]]*=[[:space:]]*true[[:space:]]*(#.*)?$' "$RUNTIME_ENV" 2>/dev/null; then
  check "embedding environment file" test -f "$EMBEDDING_ENV"
  check "semantic embedding container exists" docker container inspect guanxiang-bazi-embedding
  check "semantic embedding container is running" sh -c "[ \"\$(docker inspect --format '{{.State.Status}}' guanxiang-bazi-embedding 2>/dev/null)\" = running ]"
  check "semantic embedding restart policy is unless-stopped" sh -c "[ \"\$(docker inspect --format '{{.HostConfig.RestartPolicy.Name}}' guanxiang-bazi-embedding 2>/dev/null)\" = unless-stopped ]"
  check "semantic embedding health is healthy" sh -c "[ \"\$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' guanxiang-bazi-embedding 2>/dev/null)\" = healthy ]"
  check "semantic model cache directory" test -d "$DEPLOY_ROOT/runtime-model-cache"
fi

if [ "$failures" -gt 0 ]; then
  printf '\nRecovery verification failed: %s check(s) need attention. See docs/OPERATIONS.md.\n' "$failures" >&2
  exit 1
fi

printf '\nRecovery verification passed. The check did not restart or alter the service.\n'
