#!/usr/bin/env bash
# Install the boot and watchdog units on a systemd-based NAS.
set -euo pipefail

APP_DIR="${1:-/vol2/projects/guanxiang-bazi/app}"
UNIT_DIR="/etc/systemd/system"
SOURCE_DIR="$APP_DIR/ops/systemd"
DEPLOY_ROOT="$(dirname "$APP_DIR")"
DATA_DIR="$DEPLOY_ROOT/runtime-data"
RUNTIME_ENV="$DEPLOY_ROOT/runtime.env"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo: sudo bash ops/install-systemd-recovery.sh [app-dir]" >&2
  exit 1
fi

if [ ! -x "$(command -v systemctl)" ] || [ ! -x "$(command -v docker)" ]; then
  echo "This recovery installer requires systemd and Docker Compose v2 on the NAS." >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose v2 is unavailable. Install or enable 'docker compose' first." >&2
  exit 1
fi

if [ ! -f "$APP_DIR/docker-compose.yml" ] || [ ! -f "$SOURCE_DIR/guanxiang-bazi-bootstrap.service" ]; then
  echo "The app directory is incomplete: $APP_DIR" >&2
  exit 1
fi

escape_sed_replacement() {
  printf '%s' "$1" | sed 's/[&|\\]/\\&/g'
}

APP_DIR_ESCAPED="$(escape_sed_replacement "$APP_DIR")"
DEPLOY_ROOT_ESCAPED="$(escape_sed_replacement "$DEPLOY_ROOT")"
DATA_DIR_ESCAPED="$(escape_sed_replacement "$DATA_DIR")"
RUNTIME_ENV_ESCAPED="$(escape_sed_replacement "$RUNTIME_ENV")"

for unit in guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.service; do
  sed \
    -e "s|@APP_DIR@|$APP_DIR_ESCAPED|g" \
    -e "s|@DEPLOY_ROOT@|$DEPLOY_ROOT_ESCAPED|g" \
    -e "s|@DATA_DIR@|$DATA_DIR_ESCAPED|g" \
    -e "s|@RUNTIME_ENV@|$RUNTIME_ENV_ESCAPED|g" \
    "$SOURCE_DIR/$unit" > "$UNIT_DIR/$unit"
  chmod 0644 "$UNIT_DIR/$unit"
done
install -m 0644 "$SOURCE_DIR/guanxiang-bazi-watchdog.timer" "$UNIT_DIR/guanxiang-bazi-watchdog.timer"
chmod 0755 "$APP_DIR/ops/container-watchdog.sh"

systemctl daemon-reload
systemctl enable docker.service
systemctl enable guanxiang-bazi-bootstrap.service
systemctl enable --now guanxiang-bazi-watchdog.timer
systemctl start guanxiang-bazi-bootstrap.service

echo "Recovery services installed. Verify with:"
echo "  systemctl is-enabled docker guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer"
echo "  systemctl status guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer --no-pager"
