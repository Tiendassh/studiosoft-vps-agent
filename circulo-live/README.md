# CÍRCULO EN VIVO — MVP + Telegram

Standalone Python/FastAPI prototype for the StudioSoft VPS workspace.

## Run
`uvicorn app:app --host 0.0.0.0 --port $PORT`

## Configuration
- `OLLAMA_URL=http://127.0.0.1:11434` (local-first)
- `OLLAMA_MODEL=qwen3.5:4b`
- `CIRCULO_DB=/var/lib/circulo-live/circulo.db`
- `APP_URL=https://circulo-en-vivo.onrender.com`
- `TELEGRAM_BOT_USERNAME=PosadasVipArgentinaBot`
- `TELEGRAM_BOT_TOKEN` (secret from BotFather; never commit it)
- `TELEGRAM_WEBHOOK_SECRET` (private random string; never commit it)

When both Telegram secrets are configured, the app registers its webhook and command menu at startup. The webhook is protected with Telegram's secret-token header. Status: `GET /telegram/status`.

## Current scope
- Mobile-first dark web chat.
- Fictional adult characters Daniela (35) and Tomás (38).
- 18+ confirmation gate.
- Per-session SQLite conversation history.
- Optional local Ollama conversation engine with deterministic fallback.
- Telegram commands: /start, /catalogo, /novedades, /ayuda.
- Telegram welcome includes a direct link to the web experience.

## Not yet production-ready
This is still a prototype, not a complete social network or multimedia library. The catalog and news commands transparently report that content is not yet published. Real-user accounts/matching, moderation/reporting/blocking, consent controls, media hosting, backups, durable database storage, rate limits, and retention controls remain before broad public promotion. No real video is hosted or embedded.

Never commit bot tokens or secrets. Keep the SQLite database outside the repository and back it up.
