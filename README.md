# StudioSoft VPS Agent

Telegram-controlled project control plane for a self-hosted VPS.

## Telegram commands
- `/start`, `/help`: command guide
- `/id`: show Telegram numeric user ID
- `/status`: VPS, Ollama, OpenCode and disk readiness
- `/projects`: list project directories
- `/newproject NAME`: create a project directory and starter README under the configured workspace
- `/task PROJECT | INSTRUCTION`: validate the project and save a task JSON in `.studiosoft/queue/`
- `/tasks`: list the latest registered tasks
- `/images`: list received images

## Task queue status
The Telegram control plane can create projects and register task requests. The current task worker is still the bounded, read-only GitHub issue inventory worker; it does not yet consume the local Telegram queue or execute project code. Do not describe a task as completed merely because it was registered. The next milestone is to connect a separately sandboxed execution backend, add task status/reporting, and require approval before deployment or production changes.

## Security
- Only the configured Telegram numeric user ID can manage projects, register tasks, or upload images.
- Project names are restricted to a safe single path component; project paths are resolved and confined to the workspace.
- Task instructions are limited to 4,000 characters and stored as JSON, not executed by the bot.
- Telegram polling is outbound; no public webhook or tunnel is required.
- Received images are limited to 10 MB and JPG, PNG, WEBP, or GIF MIME types.
- Never commit tokens, passwords, SSH keys, environment files, customer data, or confidential project details.

## Workspace
Default: `/home/studiosoft/projects`

Tasks are recorded under:
`/home/studiosoft/projects/.studiosoft/queue/`

## Installation / update
The main service uses `/opt/studiosoft-vps-agent` and `/etc/studiosoft-vps-agent.env`. To update an existing installation, fast-forward the root-owned clone, copy the updated bot, then restart the Telegram service. Do not reinstall the bot or rewrite its environment file just to update application code.
