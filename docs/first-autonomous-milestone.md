# First autonomous milestone: read-only GitHub task queue

This worker is intentionally limited to static inventory and selected manifest summaries. It does not execute project code, run shell commands, modify files, or deploy.

## Task format

Create an open issue in this repository with a title beginning exactly:

`[STUDIOSOFT:ANALYZE]`

The issue body must contain one line with the project directory name:

`project: deliveryplus-final-googleai`

The directory must already exist directly under `/home/studiosoft/projects`. The worker only accepts issues authored by the configured task author (default: `Tiendassh`). It sends the full report privately to the administrator through Telegram. GitHub receives only a short completion marker to avoid processing the task again. **This repository is public:** issue titles and the `project:` alias are visible publicly. Never put credentials, customer data, private URLs, or confidential project details in an issue; use a neutral project alias.

## GitHub token

Create a fine-grained personal access token restricted to the single repository `Tiendassh/studiosoft-vps-agent`.

Required repository permissions:
- Metadata: Read-only
- Issues: Read and write

No Contents, Actions, Administration, or organization permissions are needed. Enter the token only in the VPS installer prompt. Never send it in Telegram, ChatGPT, a GitHub issue, or a commit.

## Install on the VPS

The main bot must already be installed. Update the root-owned working clone and run the installer:

```bash
git -C /root/studiosoft-vps-agent pull --ff-only
bash /root/studiosoft-vps-agent/deploy/install-readonly-worker.sh
```

The installer copies the worker and systemd unit, prompts for the token without echoing it, and enables the worker. The token is stored in the existing root-owned environment file.

Check status and logs:

```bash
systemctl status studiosoft-readonly-worker --no-pager
journalctl -u studiosoft-readonly-worker -n 50 --no-pager
```

Stop the worker at any time:

```bash
systemctl disable --now studiosoft-readonly-worker
```

## Security boundaries

- Dedicated non-root `studiosoft` service account.
- Read-only access to the project workspace.
- No shell, subprocess, model-generated commands, or project-code execution.
- Skips common dependency/build directories, symlinks, environment files, and credential filenames.
- Maximum 250 inventoried files and bounded manifest reads.
- Only owner-authored task issues with the explicit title prefix are processed.
- One private Telegram report per task; only a generic completion marker is posted publicly; no code changes.

This is the first autonomous milestone, not yet an autonomous coding agent. A later milestone must add a separately sandboxed writer, approved test-command allowlists, branch/PR delivery, and explicit approval before production changes.
