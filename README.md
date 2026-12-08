# Machine Setup

Setup, backup and restore scripts for my machines, plus a few utilities. The main goal: set up a new Mac from scratch.

## New Mac

On a blank Mac, as your normal user:

```bash
curl -fsSL https://raw.githubusercontent.com/guyguy2/machine-setup/main/bootstrap-mac.sh | bash
```

That installs the Xcode tools, clones this repo to `~/dev/automation/scripts`, then installs Homebrew, Oh My Zsh and everything in
the [`Brewfile`](Brewfile). The full sequence (GitHub sign-in, restoring settings, workspaces, manual leftovers, checks) is in
**[NEWMAC.md](NEWMAC.md)**, written for a person or an AI agent to follow.

## What is here

| Path | For | What it does |
|---|---|---|
| `bootstrap-mac.sh`, `install-homebrew-new-mac.zsh`, `Brewfile` | macOS | Blank Mac to installed packages |
| `backup-dev-environment.zsh`, `backup-ai-settings.zsh`, `push-mac-backup.zsh` | macOS | Back up Claude Code, Antigravity, `~/.agents` skills, Rex settings, dotfiles, LaunchAgents and gate scripts; push them to the private `guyguy2/mac-backup` repo |
| `restore-ai-settings.zsh` | macOS | Restore all of the above from a zip or the mac-backup clone, fixing home paths |
| `setup-android-workspace.zsh`, `setup-app-launcher.zsh`, `setup-dev-repos.zsh` | macOS | Clone the Android workspace, the app launcher and other `~/dev` repos |
| `claude-resume.py` | macOS | Types `continue` into a Claude Code tmux pane after its 5-hour limit resets |
| `keep-awake.zsh`, `google-voice-call.zsh` | macOS | Keep the Mac awake with the lid closed; place a Google Voice call |
| [`raspberry-pi/`](raspberry-pi/README.md) | Raspberry Pi OS | Snapshot and restore the Pi, plus the [`pi-status`](raspberry-pi/pi-status/README.md) status page |

Every script has `--help` with its options and exit codes, and most have `--dry-run`.

## Backups

`./backup-dev-environment.zsh` saves a copy in `data/` (gitignored) and, if the private `guyguy2/mac-backup` repo is cloned to
`~/dev/automation/mac-backup`, commits and pushes it there after a gitleaks scan. Use `--no-push` to stay local. Backups run only when
you run the script. This repo is public: backup data never goes in it.

## Raspberry Pi

On a fresh Pi image: `curl -fsSL https://raw.githubusercontent.com/guyguy2/machine-setup/main/raspberry-pi/bootstrap.sh | bash`.
`raspberry-pi/save.sh` snapshots the Pi's settings (no secrets) and `restore.sh` rebuilds from it. See
[raspberry-pi/README.md](raspberry-pi/README.md).

## Tests

```bash
uv run --with pytest pytest tests -q
```

CI and the pre-commit hook (`git config core.hooksPath .githooks`) run the same checks.

## Requirements

macOS with zsh (the default). Homebrew is installed by the setup script. The Raspberry Pi scripts need Raspberry Pi OS / Debian (arm64).

## License

MIT
