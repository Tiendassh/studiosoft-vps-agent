#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://github.com/Tiendassh/studiosoft-vps-agent.git"
APP_DIR="/opt/studiosoft-vps-agent"
SERVICE_USER="studiosoft"
ENV_FILE="/etc/studiosoft-vps-agent.env"
SERVICE_FILE="/etc/systemd/system/studiosoft-vps-agent.service"
WORKSPACE="/home/studiosoft/projects"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecutá este instalador como root: sudo bash $0"
  exit 1
fi

echo "=== StudioSoft VPS Agent: instalación inicial ==="
echo "El token se solicitará aquí y no se enviará a Telegram ni a GitHub."
read -r -s -p "Pegá el token de @Studiosoft_bot: " BOT_TOKEN
echo
if [[ -z "$BOT_TOKEN" ]]; then echo "Token vacío; cancelando."; exit 1; fi
read -r -p "Tu Telegram numeric user ID (si no lo sabés, escribí PENDIENTE): " ADMIN_ID
if [[ ! "$ADMIN_ID" =~ ^[0-9]+$ ]]; then
  echo "Necesito tu ID numérico para habilitar acceso. No lo inventes."
  echo "Abrí Telegram, enviá /id cuando el bot esté en marcha y luego ejecutá:"
  echo "  sudo nano $ENV_FILE"
  echo "  sudo systemctl restart studiosoft-vps-agent"
  ADMIN_ID="0"
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends git python3 python3-venv python3-pip ca-certificates

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/$SERVICE_USER" --shell /usr/sbin/nologin "$SERVICE_USER"
fi
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$APP_DIR" "$WORKSPACE"

if [[ -d "$APP_DIR/.git" ]]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO_URL" "$APP_DIR"
fi
chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"

python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

umask 077
cat > "$ENV_FILE" <<EOF
TELEGRAM_BOT_TOKEN=$BOT_TOKEN
TELEGRAM_ADMIN_ID=$ADMIN_ID
STUDIOSOFT_WORKSPACE=$WORKSPACE
OLLAMA_URL=http://127.0.0.1:11434
LOG_LEVEL=INFO
EOF
unset BOT_TOKEN
chmod 600 "$ENV_FILE"
chown root:root "$ENV_FILE"

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=StudioSoft VPS Agent Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/bot.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=read-only
ReadWritePaths=$WORKSPACE
RestrictSUIDSGID=true
LockPersonality=true

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now studiosoft-vps-agent
sleep 2
systemctl --no-pager --full status studiosoft-vps-agent || true
echo
echo "Instalación terminada. Si ADMIN_ID quedó en 0, el bot aún no autoriza usuarios."
echo "Logs: journalctl -u studiosoft-vps-agent -n 50 --no-pager"
echo "Para configurar el ID: sudo nano $ENV_FILE && sudo systemctl restart studiosoft-vps-agent"
