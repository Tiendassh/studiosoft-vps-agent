# StudioSoft VPS Agent

Telegram-controlled, self-hosted VPS project assistant. First milestone: secure Telegram polling, admin allowlist, health/status commands, and project discovery. Agent execution is deliberately disabled until the local execution backend is explicitly configured and tested.

## Security
- Bot token is entered locally on the VPS and stored in a root-readable environment file.
- Only the configured Telegram numeric user ID is authorized.
- Telegram polling is outbound; no public webhook or tunnel is required.
- No arbitrary shell command is exposed through Telegram.
- Do not commit tokens, passwords, SSH keys, or environment files.

## Commands
- `/start`, `/help`: welcome and command list
- `/id`: show Telegram numeric user ID (use this to configure the allowlist)
- `/status`: service and backend readiness
- `/projects`: list project directories under the configured workspace

## VPS installation
See `deploy/install-ubuntu.sh`. The installer asks for the Telegram bot token and admin Telegram user ID locally, creates a dedicated service user, installs a Python virtual environment, writes a systemd unit, and starts the service.

## Current limitation
Task execution is not enabled in this MVP. The next milestone will add a bounded OpenCode/Ollama adapter after checking which backend is actually installed and working on the target VPS.


## Autonomous task worker (first milestone)

See [the read-only GitHub task queue setup](docs/first-autonomous-milestone.md). This worker inventories selected project metadata only; it does not run commands or modify project files. The worker reads public issues without a GitHub token and sends reports privately through the existing Telegram bot.
