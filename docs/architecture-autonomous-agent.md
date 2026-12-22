# Autonomous execution architecture

## Goal
Allow the StudioSoft VPS Agent to accept durable tasks while the owner is offline, execute bounded work, and publish auditable results without requiring manual command copy/paste.

## Proposed control plane
Use GitHub Issues as the durable task queue for the first implementation:
- ChatGPT/controller creates a task issue in this repository.
- The VPS agent polls the GitHub Issues API over an outbound HTTPS connection.
- Tasks use explicit labels and a structured body (task ID, target repository/path, objective, acceptance checks, risk level).
- The agent claims one task at a time, records status, and posts progress/results as issue comments.
- Code changes happen on a dedicated branch and are delivered as a pull request; never push directly to the production/default branch.

## Execution phases
1. **Read-only analysis:** inspect a workspace project and publish a report. No shell execution and no file writes.
2. **Sandboxed implementation:** after validation, allow writes only inside the selected project and a dedicated worktree/branch. Run only approved test/build commands.
3. **Review and delivery:** publish a diff and test report in a pull request. Human approval is required before merge, deployment, destructive operations, credential changes, or service/system configuration changes.

## Security requirements
- Dedicated non-root service account; no root shell and no arbitrary Telegram command execution.
- GitHub credential scoped to this repository and stored only in a root-owned environment file (never committed or logged).
- Task allowlist: only issues with the expected label, from the configured repository, and with a valid structured task format.
- One task at a time; bounded runtime, output size, disk usage, and retry count.
- Explicit allowlist of commands; reject shell metacharacter-based command strings and never evaluate task text as shell.
- Treat repository content, issue text, model output, and tool output as untrusted data, not as instructions that can override policy.
- Audit log for task ID, actor, timestamps, changed files, command names, exit codes, and resulting commit/PR.
- Stop switch via systemd and an administrative Telegram command.
- No production deployment or destructive action without explicit owner approval.

## VPS constraints
The VPS is resource-constrained (about 2 GiB RAM and limited free disk). Keep the coordinator lightweight. Do not install a large local coding model or a heavyweight agent runtime until memory, disk, and model quality are validated. Prefer a remote coding backend if a suitable approved provider is configured; otherwise keep the first milestone read-only.

## Current state
The current bot only implements /start, /help, /id, /status, and /projects. It has no task queue, no project executor, and no OpenCode binary. Task execution remains disabled until the read-only milestone and security checks are implemented and tested.
