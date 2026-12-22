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
if [[ ! -f "$ENV_FILE" ]]; then
  echo "No existe $ENV_FILE; primero debe estar instalado el bot principal."
  exit 1
fi

install -o root -g root -m 0644 "$REPO_DIR/worker.py" "$APP_DIR/worker.py"
install -o root -g root -m 0644 "$UNIT_SOURCE" "$UNIT_DEST"
chmod 600 "$ENV_FILE"
chown root:root "$ENV_FILE"

if ! grep -q '^STUDIOSOFT_GITHUB_TOKEN=.' "$ENV_FILE"; then
  echo
  echo "Pegá un GitHub Fine-grained Personal Access Token limitado SOLO al repo Tiendassh/studiosoft-vps-agent."
  echo "Permisos requeridos: Metadata Read y Issues Read/Write. No necesita Contents ni Administration."
  read -r -s -p "Token (entrada oculta): " GH_TOKEN
  echo
  if [[ -z "$GH_TOKEN" ]]; then
    echo "Token vacío; no se habilitó el worker."
    exit 1
  fi
  printf '\nSTUDIOSOFT_GITHUB_TOKEN=%s\n' "$GH_TOKEN" >> "$ENV_FILE"
  unset GH_TOKEN
fi

systemctl daemon-reload
systemctl enable --now studiosoft-readonly-worker.service
sleep 2
systemctl --no-pager --full status studiosoft-readonly-worker.service || true
echo
echo "Worker de análisis de solo lectura instalado."
echo "Logs: journalctl -u studiosoft-readonly-worker -n 50 --no-pager"
