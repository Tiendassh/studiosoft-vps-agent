#!/usr/bin/env bash
set -Eeuo pipefail

REPO_DIR="/root/studiosoft-vps-agent"
APP_DIR="/opt/studiosoft-vps-agent"
ENV_FILE="/etc/studiosoft-vps-agent.env"
UNIT_SOURCE="$REPO_DIR/deploy/studiosoft-worker.service"
UNIT_DEST="/etc/systemd/system/studiosoft-readonly-worker.service"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecutá como root: sudo bash $0"
  exit 1
fi
if [[ ! -f "$REPO_DIR/worker.py" || ! -f "$UNIT_SOURCE" ]]; then
  echo "No encuentro la copia actualizada del repositorio en $REPO_DIR."
  echo "Actualizala primero con: git -C $REPO_DIR pull --ff-only"
  exit 1
fi
if [[ ! -f "$ENV_FILE" || ! -d "$APP_DIR/.venv" ]]; then
  echo "No existe la instalación principal de StudioSoft. Primero instalá el bot principal."
  exit 1
fi

install -o root -g root -m 0644 "$REPO_DIR/worker.py" "$APP_DIR/worker.py"
install -o root -g root -m 0644 "$UNIT_SOURCE" "$UNIT_DEST"
chmod 600 "$ENV_FILE"
chown root:root "$ENV_FILE"

systemctl daemon-reload
systemctl enable --now studiosoft-readonly-worker.service
sleep 2
systemctl --no-pager --full status studiosoft-readonly-worker.service || true
echo
echo "Worker de análisis de solo lectura instalado."
echo "No necesita un token adicional de GitHub: consulta únicamente issues públicos."
echo "Logs: journalctl -u studiosoft-readonly-worker -n 50 --no-pager"
