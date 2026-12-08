# CLAUDE.md

Guidance for Claude Code in this repo.

## What this is

Setup, backup and restore scripts for my machines. The main goal is setting up a new Mac from scratch: **follow
[NEWMAC.md](NEWMAC.md)**, the runbook written for an agent to execute. macOS zsh scripts are at the repo root; the Raspberry Pi
is in `raspberry-pi/` (its own `CLAUDE.md` and runbook, `raspberry-pi/README.md`).

This repo is **public** (`guyguy2/machine-setup`). Never commit secrets, backup data or personal files; backups go to the private
`guyguy2/mac-backup`. The repo must stay cloned at `~/dev/automation/scripts`: `~/.claude/settings.json` and the statusline point there.

## Map

| File | What it does |
|---|---|
| `bootstrap-mac.sh` | `curl \| bash` entry point on a blank Mac: Xcode tools, clone, run the installer |
| `install-homebrew-new-mac.zsh` | Installs Homebrew, Oh My Zsh (+ zsh-syntax-highlighting), then `brew bundle` on `Brewfile`. Lists failed packages, exit 4 |
| `Brewfile` | Every package (taps, formulae, casks, App Store apps via `mas`). Verify a name with `brew info --formula\|--cask NAME` before adding |
| `backup-dev-environment.zsh` | Runs `backup-ai-settings.zsh` plus the dotfiles copy into `data/` (keeps the newest of each), then `push-mac-backup.zsh` (`--no-push` skips it) |
| `backup-ai-settings.zsh` / `restore-ai-settings.zsh` | Zip and restore Claude Code, Antigravity, `~/.agents` skills, Rex settings, gate scripts and LaunchAgents; restore rewrites home paths |
| `push-mac-backup.zsh` | Copies the backup as plain files into the private mac-backup clone, then commits and pushes |
| `setup-android-workspace.zsh` | Builds `~/dev/android` from `guyguy2/android-hub` and `android-cicd` |
| `setup-app-launcher.zsh` | Clones the private app launcher and adds the `apps` alias |
| `setup-dev-repos.zsh` + `dev-repos.txt` | Clones the other `~/dev` repos tools depend on |
| `claude-resume.py` | Types `continue` into a Claude Code tmux pane after the 5-hour limit resets |
| `keep-awake.zsh`, `google-voice-call.zsh` | Standalone utilities |

Flags, defaults and exit codes are in each script's `--help` (or the docstring for `claude-resume.py`); do not duplicate them here.

## Backup rules (non-obvious)

- `~/.claude.json` is never backed up: it holds MCP API keys in plaintext. `~/.secrets` and SSH keys are not backed up either.
- `push-mac-backup.zsh` writes only into a clone containing a `.mac-backup` file, never pushes without a clean gitleaks scan
  (false positives go in that repo's `.gitleaksignore`), and leaves out downloaded plugins, synced skills, conversation history
  and credential files. From `~/.gemini` only named files are copied.
- `data/` is gitignored; only the newest backup of each type is kept.
- Restore before the first backup on a new Mac (see NEWMAC.md).

## Conventions

- zsh scripts use `#!/usr/bin/env zsh` and `set -euo pipefail`; `bootstrap-mac.sh` is bash because it runs before anything is installed.
- GNU-style options: `--help`, `--verbose`, `--dry-run`. Logging helpers `log_info`, `log_verbose`, `log_error`, `log_warning`.
- Exit codes are per script and documented in its `--help`. Do not assume one shared table.
- No emojis and no em dash character anywhere (code, comments, docs, commit messages).
- Prefer a Brewfile line over a new array or install step in a script.

## Testing

```bash
uv run --with pytest pytest tests -q     # root tests (stub brew, gh, pmset, tmux and friends; some start a private tmux server)
zsh -n script.zsh                        # syntax check
./install-homebrew-new-mac.zsh --dry-run # preview an install
```

Enable the commit hook once per clone: `git config core.hooksPath .githooks` (gitleaks, `zsh -n`/`bash -n` and shellcheck on staged
scripts, the root tests when a root script or `tests/` changes). CI (`.github/workflows/ci.yml`) runs the gitleaks, bash and Pi checks on every
push (`gh run watch`); the zsh and root-test checks run only in the hook. A bug fix gets a test that reproduces it first.

## claude-resume wiring

- `~/.claude/statusline-eastwood.sh` pipes its JSON to `claude-resume.py record` in the background.
- A StopFailure hook with no matcher in `~/.claude/settings.json` runs `claude-resume.py hook` (`--dry-run` logs instead of sending,
  `--caffeinate` stops idle sleep while waiting). Every StopFailure is logged to `~/.local/state/claude-resume/log`.
- Not yet verified: that a subscription usage limit arrives as `error: "rate_limit"` (check the log after the first real limit),
  and whether the TUI shows a menu that swallows the typed text.
