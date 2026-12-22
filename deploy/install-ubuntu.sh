#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://github.com/Tiendassh/studiosoft-vps-agent.git"
APP_DIR="/opt/studiosoft-vps-agent"
SERVICE_USER="studiosoft"
ENV_FILE="/etc/studiosoft-vps-agent.env"
SERVICE_FILE="/etc/systemd/system/studiosoft-vps-agent.service"
WORKSPACE="/home/studiosoft/projects"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecutá como root: sudo bash $0"
  exit 1
fi

echo "=== StudioSoft VPS Agent: instalación inicial ==="
GH_TOKEN=""
if [[ ! -d "$APP_DIR/.git" ]]; then
  echo "El repositorio es privado: hace falta un token GitHub fine-grained con Contents: Read-only."
  read -r -s -p "GitHub token (no se guardará): " GH_TOKEN
  echo
  if [[ -z "$GH_TOKEN" ]]; then echo "Falta el token de GitHub; cancelando."; exit 1; fi
fi
read -r -s -p "Token de @Studiosoft_bot (BotFather): " BOT_TOKEN
echo
if [[ -z "$BOT_TOKEN" ]]; then echo "Falta el token del bot; cancelando."; exit 1; fi
read -r -p "Tu Telegram numeric user ID (si no lo sabés, Enter para configurarlo después): " ADMIN_ID
if [[ ! "$ADMIN_ID" =~ ^[0-9]+$ ]]; then ADMIN_ID="0"; fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends git python3 python3-venv python3-pip ca-certificates

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/$SERVICE_USER" --shell /usr/sbin/nologin "$SERVICE_USER"
fi
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$APP_DIR" "$WORKSPACE"

if [[ -d "$APP_DIR/.git" ]]; then
  if [[ -n "$GH_TOKEN" ]]; then
    AUTH_HEADER="$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)"
    git -C "$APP_DIR" -c "http.extraheader=AUTHORIZATION: basic $AUTH_HEADER" pull --ff-only
    unset AUTH_HEADER
  fi
else
  AUTH_HEADER="$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)"
  git -c "http.extraheader=AUTHORIZATION: basic $AUTH_HEADER" clone "$REPO_URL" "$APP_DIR"
  unset AUTH_HEADER
fi
unset GH_TOKEN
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
echo "Instalación terminada."
echo "En Telegram abrí @Studiosoft_bot y enviá /id para obtener tu ID."
echo "Si ADMIN_ID quedó en 0: sudo nano $ENV_FILE ; completá TELEGRAM_ADMIN_ID y guardá."
echo "Luego: sudo systemctl restart studiosoft-vps-agent"
echo "Logs: journalctl -u studiosoft-vps-agent -n 50 --no-pager"
