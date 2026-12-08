# Machine Setup

Setup, backup and restore scripts for my machines, plus a few utilities.

| Directory | For | What it does |
|---|---|---|
| repo root (`*.zsh`) | macOS | Back up and restore Claude Code / Antigravity settings and dotfiles, set up a new Mac with Homebrew, and a Google Voice launcher |
| [`raspberry-pi/`](raspberry-pi/README.md) | Raspberry Pi OS / Debian | Snapshot and restore the whole Pi setup (shell config, apt and Homebrew packages, Tailscale, app settings), plus the Hermes / OpenClaw launchers and the [`pi-status`](raspberry-pi/pi-status/README.md) status web page |

## Raspberry Pi

`raspberry-pi/save.sh` snapshots this Pi's settings into `raspberry-pi/snapshot/` (text only: no secrets, no files over 100 KB). The Pi's `upd` command runs it after every update and pushes the result here. `raspberry-pi/restore.sh` rebuilds a fresh image from that snapshot.

```bash
# On a new Pi / fresh image
git clone https://github.com/guyguy2/machine-setup ~/dev/machine-setup
cd ~/dev/machine-setup/raspberry-pi
./restore.sh --dry-run     # preview
./restore.sh               # apt, Tailscale, Homebrew, Oh My Zsh, dotfiles, status page, systemd
```

The agent launchers live in `raspberry-pi/bin/` and the status web page in `raspberry-pi/pi-status/`; `~/dev/scripts` and `~/dev/pi-status` are symlinks to them. See [raspberry-pi/README.md](raspberry-pi/README.md) for the steps, options and what is (and is not) backed up.

## macOS scripts

- **backup-ai-settings.zsh** - Backs up Claude Code, Gemini Antigravity, shared `~/.agents` skills, and Rex terminal settings to a timestamped zip file
- **restore-ai-settings.zsh** - Restores Claude Code, Gemini Antigravity, shared `~/.agents` skills, and Rex terminal settings (including macOS `com.superlogical.rex` preferences) from a backup zip, fixing absolute home directory paths
- **backup-dev-environment.zsh** - Orchestrates a comprehensive backup of AI/Rex settings and dotfiles (.zshrc, .gitconfig, Homebrew packages, etc.)
- **push-mac-backup.zsh** - Run by `backup-dev-environment.zsh`: copies the backup as plain files into a clone of the private `guyguy2/mac-backup` repo, then commits and pushes it after a gitleaks scan
- **setup-app-launcher.zsh** - Clones the app launcher (private `guyguy2/app-launcher` repo) into `~/dev/tools/app-launcher` and adds the `apps` alias to `~/.zshrc`
- **setup-android-workspace.zsh** - Bootstraps the `~/dev/android` workspace framework by creating `prod/`, `wip/`, `games/`, and `prototypes/`, cloning `android-hub` and `android-cicd` from GitHub, writing `.agents/skills.json`, and running `android-hub/bootstrap.sh`
- **google-voice-call.zsh** - Enhanced Google Voice call launcher with contacts and call history
- **install-homebrew-new-mac.zsh** - Comprehensive Mac setup script with Homebrew installation and app configuration (including Rex via the `rex-app` cask)
- **keep-awake.zsh** - Temporarily prevents the Mac from sleeping when the lid is closed (even on battery with no display) using `pmset disablesleep`
- **claude-resume.py** - Types `continue` + Enter into a Claude Code tmux pane after its 5-hour usage limit resets (wired in through the statusline and a StopFailure hook; see CLAUDE.md)

Each macOS script is executable and includes a `--help` option for detailed usage information:

```bash
# Backup Claude Code and Gemini Antigravity settings
./backup-ai-settings.zsh

# Restore AI & Rex settings and fix paths
./restore-ai-settings.zsh data/ai-settings-TIMESTAMP.zip

# Backup entire development environment (AI/Rex settings + dotfiles)
./backup-dev-environment.zsh

# Bootstrap the Android workspace framework (~/dev/android) from GitHub
./setup-android-workspace.zsh
./setup-android-workspace.zsh --dry-run
./setup-android-workspace.zsh --pull

# Restore the app launcher and its `apps` alias (private repo: `gh auth login` first)
./setup-app-launcher.zsh
./setup-app-launcher.zsh --dry-run

# Make a Google Voice call
./google-voice-call.zsh 8558701311

# Set up a new Mac with Homebrew
./install-homebrew-new-mac.zsh

# Keep Mac awake with the lid closed for 60 minutes (default) or custom duration
./keep-awake.zsh
./keep-awake.zsh -m 120
```

Make sure scripts have execution permissions: `chmod +x script-name.zsh`

## Android Workspace Setup

The shared Android workspace framework (skills, `AGENTS.md`, `README.md`, `scripts/`, `tools/kanban/`, and local CI/CD pipelines) lives in GitHub under `guyguy2/android-hub` and `guyguy2/android-cicd`. Individual app and game repos are backed up in their own GitHub repositories.

To rebuild `~/dev/android` on a fresh Mac, run `./setup-android-workspace.zsh` (or do it manually):

```bash
mkdir -p ~/dev/android/{prod,wip,games,prototypes}
git clone https://github.com/guyguy2/android-hub.git ~/dev/android/android-hub
git clone https://github.com/guyguy2/android-cicd.git ~/dev/android/cicd
bash ~/dev/android/android-hub/bootstrap.sh
```

After cloning any individual app or game repos into `prod/`, `games/`, or `wip/`, re-run `bash ~/dev/android/android-hub/bootstrap.sh` to symlink shared skills into those repos. Signing keystores live outside the repo under `~/.config/android-cicd/keystores/` and are restored separately (Dropbox + LastPass).

## Mac settings backup

`./backup-dev-environment.zsh` saves a local copy in `data/` and, when the private `guyguy2/mac-backup` repo is cloned to `~/dev/automation/mac-backup`, commits and pushes it there. Pushing needs gitleaks (`brew install gitleaks`). Use `--no-push` to stay local. Backups run only when you run the script.

```bash
gh repo clone guyguy2/mac-backup ~/dev/automation/mac-backup   # once per Mac
```

## Settings on a new Mac

Run after `install-homebrew-new-mac.zsh`, which replaces `~/.zshrc`. The restore replaces `~/.claude` and related folders, so it is meant for a fresh machine.

```bash
brew install gitleaks
gh auth login        # answer Yes to "Authenticate Git", or run: gh auth setup-git
gh repo clone guyguy2/mac-backup ~/dev/automation/mac-backup
./restore-ai-settings.zsh ~/dev/automation/mac-backup/ai-settings
cp ~/dev/automation/mac-backup/dotfiles/.zshrc ~/dev/automation/mac-backup/dotfiles/.gitconfig ~
```

Downloaded plugins and synced skills are not in the backup. `plugins.txt` in that repo lists the marketplaces and plugins; check `/plugin` in Claude Code after restoring.

## App launcher on a new Mac

```bash
git clone https://github.com/guyguy2/machine-setup ~/dev/automation/scripts
cd ~/dev/automation/scripts
./install-homebrew-new-mac.zsh   # replaces ~/.zshrc, so run it first
gh auth login                    # answer Yes to "Authenticate Git"
./setup-android-workspace.zsh    # provides the kanban command
./setup-app-launcher.zsh
```

Not restored by these steps: the Kanban TLS certificate and LaunchAgent, and the other local apps listed in the launcher's `apps.json`.

## Requirements

- macOS scripts: macOS and Zsh (the macOS default). Individual scripts may also need:
  - Homebrew (`install-homebrew-new-mac.zsh` installs it automatically)
  - Chrome browser (`google-voice-call.zsh`)
  - Claude Code or Gemini Antigravity CLI installed (`backup-ai-settings.zsh` / `restore-ai-settings.zsh`)
- `raspberry-pi/` scripts: Raspberry Pi OS / Debian (arm64). `save.sh` and `restore.sh` are bash, so they run on a fresh image; the agent launchers use zsh.

## License

MIT
