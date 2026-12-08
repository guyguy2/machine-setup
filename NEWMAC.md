# New Mac runbook

How to set up a blank Mac from this repo. Written for a person or an AI agent to follow top to bottom.
For a Raspberry Pi see [raspberry-pi/README.md](raspberry-pi/README.md).

## Rules

- Run everything as your normal user, never with `sudo` (Homebrew refuses root; scripts ask for a password when they need one).
- Order matters. Restore (step 5) before the first backup, or the backup overwrites the saved one with an empty Mac.
- The repo must live at `~/dev/automation/scripts`: `~/.claude/settings.json` hooks and the statusline point there.
- Scripts are safe to re-run. Where a script has `--dry-run`, run that first.
- These steps need the person: Apple ID and App Store sign-in, the Xcode dialog, the Homebrew sudo password, `gh auth login`,
  app sign-ins and privacy permissions. An agent should ask the person to run those (in Claude Code: type `! <command>`).
- This repo is public. Secrets, backups and personal files never go in it; they live in the private `guyguy2/mac-backup`.

## 1. Before you start (manual)

1. Sign in to iCloud and the App Store (Brewfile installs App Store apps through `mas`, which needs the sign-in).
2. Run Software Update.

## 2. Bootstrap

```bash
curl -fsSL https://raw.githubusercontent.com/guyguy2/machine-setup/main/bootstrap-mac.sh | bash
```

This installs the Xcode command line tools (accept the dialog), clones this repo to `~/dev/automation/scripts` and runs
`install-homebrew-new-mac.zsh`, which installs Homebrew (asks for your password), Oh My Zsh with the
`zsh-syntax-highlighting` plugin, and everything in the [Brewfile](Brewfile): taps, formulae, casks, App Store apps.

Preview first with `... | bash -s -- --dry-run`. Without the one-liner:
`xcode-select --install`, `git clone https://github.com/guyguy2/machine-setup ~/dev/automation/scripts`, then
`./install-homebrew-new-mac.zsh`.

Packages that fail are listed at the end and the exit code is 4. Fix the name in the Brewfile (check with
`brew info --formula NAME` or `--cask NAME`) or install it by hand, then re-run. Two App Store apps are not installed by
id and need doing by hand: Fudget and GCal for Google Calendar.

## 3. GitHub sign-in

Open a new terminal (so the new PATH loads), then:

```bash
gh auth login        # answer Yes to "Authenticate Git"
gh auth setup-git
```

## 4. Open Rex once

Launch Rex from Applications. The restore sets up Rex hosts through the `rex` command, which exists only after the app has run;
without it the restore skips the hosts with a warning.

## 5. Restore settings and dotfiles

```bash
gh repo clone guyguy2/mac-backup ~/dev/automation/mac-backup
cd ~/dev/automation/scripts
./restore-ai-settings.zsh --dry-run ~/dev/automation/mac-backup/ai-settings
./restore-ai-settings.zsh ~/dev/automation/mac-backup/ai-settings
```

This restores Claude Code, Antigravity, shared `~/.agents` skills, Rex settings, the `~/.local/bin` gate scripts and the custom
LaunchAgents (copied, not loaded). It replaces `~/.claude`, so run it on a fresh machine only. Then the dotfiles, which win over
the default `~/.zshrc` that Oh My Zsh wrote:

```bash
dot=~/dev/automation/mac-backup/dotfiles
cp $dot/.zshrc $dot/.gitconfig ~
mkdir -p ~/.ssh ~/.gemini && cp $dot/.ssh-config ~/.ssh/config && chmod 600 ~/.ssh/config
cp -R $dot/.gemini/. ~/.gemini/
```

Open a new terminal afterwards. `$dot/Brewfile.dump` is only a record of what the old Mac had installed.
Plugins are not in the backup; `plugins.txt` in mac-backup lists them, check `/plugin` in Claude Code.

## 6. Workspaces and repos

```bash
./setup-android-workspace.zsh   # ~/dev/android from guyguy2/android-hub and android-cicd (private: needs step 3)
./setup-app-launcher.zsh        # the `apps` launcher (private repo)
./setup-dev-repos.zsh           # other ~/dev repos listed in dev-repos.txt
```

Each has `--dry-run`. Run `setup-app-launcher.zsh` after step 5 so the `apps` alias is not lost when `~/.zshrc` is replaced.

## 7. Services

```bash
sudo brew services start tailscale
tailscale up
```

Load the LaunchAgents that step 5 copied (it printed one `launchctl bootstrap gui/$(id -u) <plist>` line per agent).

## 8. Manual leftovers

Nothing automates these; they are not in the backup on purpose or not yet.

- **Claude Code:** `/login`, then re-add MCP servers. `~/.claude.json` is excluded because it holds API keys in plaintext.
- **SSH key:** generate a new one (`ssh-keygen -t ed25519`), add it with `gh ssh-key add ~/.ssh/id_ed25519.pub`, and authorize it
  on the Raspberry Pi and any other machines. The old private key is never backed up.
- **Secrets:** recreate `~/.secrets` (mode 600).
- **Sign in:** Dropbox, Google Drive, Chrome, Docker Desktop, Telegram, WhatsApp, Todoist, Obsidian.
- **Privacy permissions** (System Settings, Privacy and Security): Accessibility and Input Monitoring for Hammerspoon,
  Karabiner, Handy, MacWhisper and BetterCmdTab.
- **Android keystores** live under `~/.config/android-cicd/keystores/`, restored from Dropbox and LastPass.
- **Not in the backup:** `~/.claude/hooks/`, `~/.hammerspoon`, `~/.tmux.conf`, `~/.config/{karabiner,ghostty,zed,atuin}`, Espanso
  config, Dock and Finder settings. Copy them from the old Mac or set them again.
- **Local-only repos** that have no GitHub origin (for example `~/dev/ai/ai-tools/gws` behind `gwsx`) cannot be cloned; copy them over.
- **Commit hooks** for this repo: `git -C ~/dev/automation/scripts config core.hooksPath .githooks`.

## 9. Verify

| Check | Command | Expect |
|---|---|---|
| Packages installed | `brew bundle check --file=~/dev/automation/scripts/Brewfile` | "The Brewfile's dependencies are satisfied." |
| GitHub sign-in | `gh auth status` | logged in |
| Secret scanner (backup push needs it) | `gitleaks version` | a version |
| Repo tests | `cd ~/dev/automation/scripts && uv run --with pytest pytest tests -q` | all pass |
| Backup works | `./backup-dev-environment.zsh --verbose` | "backup completed successfully" and a push to mac-backup |
| Claude Code | `claude --version`, then `/plugin` inside it | version; plugins listed |

## Keeping it current

- `./backup-dev-environment.zsh` backs up settings and dotfiles and pushes them to mac-backup. It also saves a `brew bundle dump`
  of this Mac; compare it with the Brewfile to see what is missing: `brew bundle dump --file=- | diff - Brewfile`.
- New package: add a line to the [Brewfile](Brewfile) (verify the name first) and commit.
- New repo other tools depend on: add it to `dev-repos.txt`.
