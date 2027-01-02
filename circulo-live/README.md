# CÍRCULO EN VIVO — MVP
Standalone Python/FastAPI prototype for the StudioSoft VPS workspace.

## Run on the VPS
Create an isolated virtualenv, install requirements, then:
`uvicorn app:app --host 127.0.0.1 --port 8022`

Suggested reverse-proxy/tunnel ingress: a dedicated hostname routed to 127.0.0.1:8022. Do not reuse or overwrite existing Cami/GUSTY services.

## Configuration
- `OLLAMA_URL=http://127.0.0.1:11434` (local-first)
- `OLLAMA_MODEL=qwen3.5:4b`
- `CIRCULO_DB=/var/lib/circulo-live/circulo.db`
- `TELEGRAM_BOT_USERNAME` may be used by a future Telegram deep-link integration.

## Current scope
- Mobile-first dark web chat.
- Fictional adult characters Daniela (35) and Tomás (38).
- 18+ confirmation gate.
- Per-session SQLite conversation history.
- Optional local Ollama conversation engine with deterministic fallback.
- Quick actions for surprise, story sharing and group games.
- Health endpoint at `/health`.

## Not yet connected
This is a prototype, not a production social network. Telegram bot deep links, real-user accounts/matching, moderation/reporting/blocking, consent controls, media hosting, backups, and external access authentication must be completed before opening it to other users. No real video is embedded or hosted.

## Safety and privacy
Do not expose the service publicly until authentication, rate limits, abuse reporting, retention controls, and TLS ingress are configured. Keep the SQLite database outside the repository and back it up. Never commit bot tokens or secrets.
