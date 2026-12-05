# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is a collection of setup, backup and utility scripts for my machines: macOS scripts at the repo root and Raspberry Pi scripts in `raspberry-pi/`. The scripts are written in Bash and Zsh, focusing on system setup, Claude Code backup, and communication tools.

## Core Scripts

### backup-dev-environment.zsh
Orchestrates comprehensive backup of development environment settings including AI CLI configurations (Claude Code and Gemini Antigravity), Rex terminal settings, and dotfiles.

**Key features:**
- Orchestrates backup of AI/Rex settings and essential dotfiles in one operation
- Creates timestamped outputs in `data/` and keeps only the 1 most recent backup of each type
- Backs up .zshrc, .gitconfig, and .ssh/config alongside AI & Rex settings
- Supports `--skip-settings` (and `--skip-claude` alias) and `--skip-dotfiles` flags
- Verbose mode for detailed output
- Structured exit codes (0=success, 1=general error, 2=missing files, 3=backup failed)

**What gets backed up:**
- Claude Code, Gemini Antigravity, shared `~/.agents` skills, and Rex terminal settings (via [backup-ai-settings.zsh](file:///Users/guy/dev/automation/scripts/backup-ai-settings.zsh))
- `~/.zshrc` - Shell configuration
- `~/.gitconfig` - Git configuration
- `~/.ssh/config` - SSH configuration (if present)
- Homebrew installed packages list (formulae and casks)

**Usage:**
```bash
./backup-dev-environment.zsh                    # Create full backup
./backup-dev-environment.zsh --verbose          # Show detailed output
./backup-dev-environment.zsh --skip-dotfiles    # Only backup AI & Rex settings
```

**Directory structure created:**
```
data/
├── ai-settings-20261128-120000.zip
└── dotfiles-20261128-120000/
    ├── .zshrc
    ├── .gitconfig
    ├── .ssh-config (if ~/.ssh/config exists)
    └── homebrew-packages.txt
```

**Restoring from backup:**
```bash
# Restore AI & Rex settings (rewrites home paths, preserves symlinks, imports Rex macOS preferences)
./restore-ai-settings.zsh data/ai-settings-*.zip

# Restore dotfiles
cp data/dotfiles-*/.zshrc ~
cp data/dotfiles-*/.gitconfig ~
cp data/dotfiles-*/.ssh-config ~/.ssh/config  # if present

# Restart terminal and AI CLI tools
```

### push-mac-backup.zsh
Run at the end of `backup-dev-environment.zsh` (skip with `--no-push`). Copies the backup as plain files into `~/dev/automation/mac-backup` (private `guyguy2/mac-backup`; override with `MAC_BACKUP_DIR`), commits and pushes.

- Writes only into a clone containing a `.mac-backup` file; no clone means skip
- Never pushes without a clean gitleaks scan; false positives go in that repo's `.gitleaksignore`
- Leaves out downloaded plugins, synced skills, conversation history and credential files; from `~/.gemini` only named files are copied. This repo is public: backup data never goes here
- Restore with `./restore-ai-settings.zsh <clone>/ai-settings` (a folder or a zip is accepted)

### backup-ai-settings.zsh
Backs up essential Claude Code and Gemini Antigravity CLI settings to a timestamped zip file for easy restoration on a new Mac.

**Note:** This script is also used by `backup-dev-environment.zsh` for orchestrated backups.

**Key features:**
- Backs up settings.json, statusline scripts, custom agents, slash commands, keybindings, and plugins for both tools
- Creates timestamped zip files (e.g., ai-settings-20260703-120000.zip)
- Supports custom output filenames with `--output` option
- Verbose mode for detailed output
- Structured exit codes (0=success, 1=general error, 2=missing settings, 3=zip creation failed)

**Files backed up:**
- **Claude Code:**
  - `~/.claude/settings.json` - Hooks, statusline, preferences
  - `~/.claude/CLAUDE.md` - Global instructions for Claude Code
  - `~/.claude/statusline-*.sh` - Custom statusline scripts
  - `~/.claude/commands/` - Personal slash commands (if present)
  - `~/.claude/skills/` - Personal skills (if present)
  - `~/.claude/agents/` - Custom agents (if present)
  - `~/.claude/plugins/` - Installed plugins and marketplaces (if present)
  - `~/.claude.json` is intentionally excluded - it stores MCP server API keys/tokens in plaintext
- **Shared Global Skills (`~/.agents`):**
  - `~/.agents/skills/` - Canonical cross-agent skills (e.g. `browser-feedback-loop`, `rex`, `android-cli`, `codebase-memory`)
  - `~/.agents/.skill-lock.json` - Skill lock metadata (if present)
  - `~/.local/bin/*` symlinks pointing into `~/.agents/skills/` (e.g. `chrome-debug`, `browser-ctl`)
- **Gemini Antigravity CLI & Global Customizations:**
  - `~/.gemini/antigravity-cli/settings.json` - Main CLI configuration
  - `~/.gemini/antigravity-cli/keybindings.json` - Custom shortcut keybindings (if present)
  - `~/.gemini/antigravity-cli/bin/` - Custom scripts including `statusline.py` (excludes `webm_encoder` binary)
  - `~/.gemini/antigravity-cli/{commands,skills,agents,plugins}/` - CLI-scoped customizations (if present)
  - `~/.gemini/config/{config,mcp_config,hooks,skills,plugins,rules}.json` - Global Antigravity configuration & MCP servers
  - `~/.gemini/config/{skills,rules,plugins,sidecars}/` - Global Antigravity skills, rules, plugins, and sidecars
  - `~/.gemini/GEMINI.md`, `~/.gemini/{agents,commands,skills}/` - Global Gemini/Antigravity user rules, subagents, commands, and skills
- **Rex Terminal:**
  - `~/.config/rex/` - `init.lua`, `agent-session-start.sh`, and any custom helper modules
  - Filtered portable macOS preferences from `~/Library/Preferences/com.superlogical.rex.plist` (stored as `.rex-backup/com.superlogical.rex.plist` inside the zip, merged via `defaults import` by `restore-ai-settings.zsh`)
  - Remote Rex hosts (`.rex-backup/hosts.json`, if any are configured)

**Usage:**
```bash
./backup-ai-settings.zsh                    # Create timestamped backup
./backup-ai-settings.zsh -o my-backup.zip   # Custom filename
./backup-ai-settings.zsh --verbose          # Show detailed output
```

**Restoring from backup:**
```bash
./restore-ai-settings.zsh data/ai-settings-20260703-120000.zip
# Restart terminal or CLI tools to load restored settings
```

### setup-android-workspace.zsh
Bootstraps the `~/dev/android` workspace framework on a fresh or existing Mac from GitHub. Because shared skills, READMEs, scripts, and `tools/kanban` live in `guyguy2/android-hub` and CI/CD pipelines live in `guyguy2/android-cicd`, no separate workspace archive is needed.

**Key features:**
- Creates the workspace root (`~/dev/android` or `--dir DIR`) and category folders (`prod/`, `wip/`, `games/`, `prototypes/`)
- Clones `guyguy2/android-hub` into `android-hub/` and `guyguy2/android-cicd` into `cicd/` (idempotent; skips existing clones unless `--pull` is passed, and skips pulling dirty repos)
- Writes `.agents/skills.json` if missing so agents discover both hub and `cicd` skills
- Runs `android-hub/bootstrap.sh` to wire workspace symlinks (`AGENTS.md`, `CLAUDE.md`, `README.md`, `STATE.md`, `scripts/`, `tools/`, `.agents/skills`, `.claude/skills`, `~/.local/bin/kanban`) and sync skills into cloned sub-repos
- Supports `--dir DIR`, `--pull`, `--skip-cicd`, `--dry-run`, `--verbose`, and `--help`
- Structured exit codes (0=success, 1=invalid argument/conflict, 2=missing dependency, 3=git failed, 4=bootstrap failed)

**Usage:**
```bash
./setup-android-workspace.zsh                   # Bootstrap ~/dev/android
./setup-android-workspace.zsh --dry-run         # Preview actions
./setup-android-workspace.zsh --pull            # Fast-forward update existing core clones
uv run --with pytest pytest tests/test_setup_android_workspace.py -q
```

### setup-app-launcher.zsh
Restores the app launcher (the `apps` TUI) on a new Mac. Its code and `apps.json` live in the private repo `guyguy2/app-launcher`, which is the only backup; commit and push there after changes. `backup-dev-environment.zsh` does not copy it.

- Clones into `~/dev/tools/app-launcher` and appends the `apps` alias to `~/.zshrc`; an existing clone or alias is left as is
- Needs `gh auth login` first; run after `install-homebrew-new-mac.zsh`, which replaces `~/.zshrc`
- `--dry-run` previews; `APP_LAUNCHER_REPO` overrides the clone URL (used by tests)

### install-homebrew-new-mac.zsh
Comprehensive Mac setup script that automates Homebrew installation and configuration of development environment.

**Key features:**
- Modular package organization (development core tools, CLI utilities, containers, network tools, GUI apps)
- Supports command-line options: `--verbose`, `--dry-run`, `--skip-homebrew`, `--skip-terminal`, `--skip-cli-tools`, `--skip-gui-apps`
- Structured exit codes (0=success, 1=general error, 2=missing dependency, 3=network error, 4=install failed, 5=disk space error)
- Progress indicators and comprehensive validation

**Package groups:**
- DEV_CORE_TOOLS: git, gh, node, python, uv, bun
- DEV_CLI_UTILS: eza, ripgrep, tree, ffmpeg, macmon, glow, inshellisense, scrcpy
- CONTAINER_TOOLS: docker
- NETWORK_TOOLS: telnet, tailscale (CLI + tailscaled formula, not the GUI app)
- TERMINAL_APPS: warp, ghostty (plus Rex installed via direct DMG in `install_rex_app()` since Superlogical Rex has no Homebrew cask yet)
- DEV_GUI_APPS: visual-studio-code, docker-desktop, jetbrains-toolbox, opencode, claude, cmux (via manaflow-ai/cmux tap), antigravity-cli
- PRODUCTIVITY_APPS: todoist, dropbox, macwhisper, iina, bettercmdtab, caskhub, handy, bramble, bentobox
- COMMUNICATION_APPS: whatsapp, zoom, google-chrome
- DEV_CLI_UTILS includes todoist-cli (now on Homebrew core), whatsapp-cli

**Usage:**
```bash
./install-homebrew-new-mac.zsh                      # Install everything
./install-homebrew-new-mac.zsh --dry-run            # Preview changes
./install-homebrew-new-mac.zsh --skip-gui-apps      # Skip GUI applications
```

### google-voice-call.zsh
Enhanced Google Voice call launcher with multi-browser support, contacts, and call history.

**Key features:**
- Multi-browser support (Chrome, Safari, Firefox, Edge)
- Contact management system (`~/.google-voice-contacts.txt`)
- Call history tracking (`~/.google-voice-history.txt`)
- Phone number format validation and normalization
- Configuration file support (`~/.google-voice-call.conf`)

**Phone number formats supported:**
- 10-digit US: `8558701311`
- International: `+44-20-7946-0958`
- Formatted: `(855) 870-1311`, `855.870.1311`

**Usage:**
```bash
./google-voice-call.zsh 8558701311                          # Call number
./google-voice-call.zsh -b safari 8558701311                # Use Safari
./google-voice-call.zsh --add-contact "Pizza Place" 8558701311  # Save contact
./google-voice-call.zsh "Pizza Place"                       # Call saved contact
./google-voice-call.zsh --history                           # View call history
./google-voice-call.zsh --list-contacts                     # List contacts
```

### keep-awake.zsh
Temporarily keeps the Mac awake with the lid closed (even on battery with no external display) using `pmset disablesleep`, then restores normal sleep behavior automatically when time expires, on Ctrl-C, or when the terminal closes.

**Key features:**
- Re-runs itself with `sudo` once at startup so reverting `pmset disablesleep 0` never blocks on a password prompt while the lid is closed
- Signal traps (`EXIT`, `INT`, `TERM`, `HUP`) ensure sleep prevention is turned back off cleanly
- Supports custom duration (`-m` / `--minutes`, default 60), `--status`, and `--off` recovery flag
- Refuses to start (before any sudo prompt) if prevention is already on, since stopping would switch it off for another session; `-f` / `--force` takes over
- Battery floor: on battery power it turns prevention off early below `-b` / `--min-battery` percent (default 15, 0 disables) and refuses to start below it; ignored on AC
- Waits against a wall-clock deadline in 30-second steps instead of one long sleep

**Usage:**
```bash
./keep-awake.zsh                # Stay awake for 60 minutes (default)
./keep-awake.zsh -m 120         # Stay awake for 2 hours
./keep-awake.zsh --status       # Check whether lid-closed sleep prevention is active
./keep-awake.zsh --off          # Turn off immediately (e.g. if previously force-killed)
./keep-awake.zsh -b 30          # Stop early below 30% battery (default 15)
uv run --with pytest pytest tests/test_keep_awake.py -q   # tests (pmset/sudo/id/sleep are stubbed)
```

### claude-resume.py
Types `continue` + Enter into the tmux pane of a Claude Code session after its 5-hour usage limit resets. Stdlib-only Python.

**How it works:**
- `record` (statusline hook): `~/.claude/statusline-eastwood.sh` pipes its JSON to `claude-resume.py record` in the background; this saves `rate_limits.five_hour.resets_at` per session under `~/.local/state/claude-resume/`
- `hook` (StopFailure hook, no matcher, in `~/.claude/settings.json`): returns instantly and starts a detached waiter that sleeps until the reset + 45s, then runs `tmux send-keys` against `$TMUX_PANE`
- Only the 5-hour window is acted on; weekly and per-model limits are skipped, as are resets more than 5.5h away
- Before sending it skips if the transcript shows new user/assistant activity since scheduling (you or Claude's built-in `autoContinueAtUsageLimit` got there first), if the pane is gone, if the Claude process recorded at hook time is no longer running in that pane (pane reused for vim, a new session, etc.), if a newer waiter owns the pane, or if it sent to that pane in the last 5 minutes. If the Claude PID or transcript is unavailable it requires the "Usage limit reached" footer on screen instead. The built-in feature can stay on; this is the backup.
- Every StopFailure is logged to `~/.local/state/claude-resume/log` (error, error_details, last_assistant_message). It is not yet verified that a subscription usage limit arrives as `error: "rate_limit"`; check the log after the first real limit hit.
- Untested against a real limit: whether the TUI shows a menu that would swallow the typed text.

**Usage:**
```bash
./claude-resume.py status                       # list scheduled waiters
./claude-resume.py send --pane %8 "text"        # type text + Enter into a pane now (no state checks)
./claude-resume.py hook --dry-run               # (as the hook command) log instead of sending
./claude-resume.py hook --caffeinate            # keep the Mac from idle-sleeping while waiting
uv run --with pytest pytest tests/ -q           # tests (start a private tmux server)
```

## Raspberry Pi (raspberry-pi/)

Bash scripts that rebuild a Raspberry Pi 5 (Raspberry Pi OS / Debian) from a blank card. Not macOS.
**To set up or restore a Pi, follow `raspberry-pi/README.md`**: it is the runbook, written for an AI agent to execute.

- `raspberry-pi/bootstrap.sh`: `curl | bash` entry point on a fresh image (installs git, clones, runs `restore.sh`).
- `raspberry-pi/restore.sh [--dry-run] [--only steps]`: steps apt-sources apt system tailscale brew uv npm omzsh
  dotfiles github repos links pihole agents pi-status rei mail lab alerts shell systemd (an unknown name exits 2). Safe to re-run;
  failed npm/agents installs are listed at the end (exit 1).
- `raspberry-pi/save.sh [--push]`: rewrites `raspberry-pi/snapshot/` (dotfiles, apt/Homebrew/uv/npm lists, units,
  `system.txt`, `repos.txt`) and commits only `snapshot/`; then warns about unpushed work in `~/dev`. `upd` runs it.
- No secrets in git (public repo). Agent state, sign-ins, secrets and app data go in the nightly encrypted restic
  backup on Google Drive (`raspberry-pi/backup/`, design in `raspberry-pi/MULTI-PI.md`), restored with
  `pi-restore-state` (dry run first, `--yes` to write). New secret or data file to keep → `raspberry-pi/backup/includes.txt`.
  Never put secrets, SSH private keys, history or files over 100 KB in `snapshot/` (`save.sh` enforces this). Add
  paths to the `dotfiles` list at the top of `save.sh`.
- Folders symlinked from `~/dev` (edit them here, never keep a second copy): `bin/` (`~/dev/scripts`: Hermes,
  OpenClaw launchers), `pi-status/` (`~/dev/pi-status`), `services/pihole/` (`~/dev/pihole`: Pi-hole
  docker compose; `.env` gitignored), `services/hermes-proxy/` (`~/dev/hermes-proxy`: Caddyfile that serves Hermes under `/hermes` on the tailnet), and, outside the repo, `~/dev/openclaw_node` → `~/.local/share/openclaw_node` (the npm
  project `openclaw-gateway.service` runs from; OpenClaw is on hold). Pi-hole's data is in `~/.local/share/pihole`.
- `raspberry-pi/pi-status/` is the Pi's status web page (uv project, stdlib-only server, pytest + Playwright tests; see
  its README). It runs as the user unit `pi-status.service`, published over HTTPS by `tailscale serve --bg 8080`. The
  page doesn't poll and offers a Restart now button when its code on disk is newer than the running server. Run
  `uv run pytest` in `~/dev/pi-status` after changing it. The Python is type-checked with pyright and kept at 0 errors.
  The JavaScript is inline in `index.html`; use grep there. Commit `pi-status/` changes yourself.
- After changing a script: `shellcheck -S warning raspberry-pi/*.sh` and `raspberry-pi/restore.sh --dry-run`.
- `.githooks/pre-commit` (on via `git config core.hooksPath .githooks`; restore.sh's links step sets it): gitleaks on
  staged changes, the tailnet name, `bash -n` + shellcheck on staged bash scripts, the pi-checkup tests when
  `checkup/` is staged. `.github/workflows/ci.yml` runs gitleaks on all history, the script checks and the pi-checkup
  tests on every push (`gh run watch`).
- `raspberry-pi/docker/README.md`: notes on the Docker setup, how to add a container service, and Caddy 2 as a
  possible single reverse proxy later.
- `raspberry-pi/checkup/` (see its README): `pi-checkup [domain...]`, a read-only checkup (health services docker repos updates packages security agents backup
  drift), OK/INFO/WARN lines, exit 1 on warnings. The `pi-checkup` skill (`checkup/skill/`) runs it and sends an agent per
  domain with warnings. Add mechanical checks here, not to the skill; accepted warnings go in its `ACCEPTED` list.
- `raspberry-pi/alert/`: `pi-alert`, Telegram alerts from the Hermes bot (failed units via top-level `OnFailure=`
  drop-ins, user and system; 08:00 digest of new pi-checkup warnings; 5-minute docker/Pi-hole watch). Tests in
  `alert/tests` (pre-commit and CI run them). README.md "Alerts".
- `save.sh --to DIR` writes a snapshot to a new DIR instead (pi-checkup's drift check compares it with `snapshot/`).
- `raspberry-pi/IDEAS.md` is the backlog of possible new uses for the Pi (none set up yet). When one gets built, move
  it into the runbook and delete its row there.

## Development Environment

### Shell Scripts
- All shell scripts use `set -euo pipefail` for strict error handling
- Consistent exit code patterns across scripts
- Logging functions: `log_info()`, `log_verbose()`, `log_error()`, `log_warning()`
- Command-line parsing with GNU-style options (`--help`, `--verbose`, `--dry-run`)

### Shell Configuration (.zshrc)
Personal Zsh configuration file with oh-my-zsh setup and custom aliases.

**Key configuration:**
- oh-my-zsh framework with "robbyrussell" theme (default)
- Git plugin enabled for enhanced git command completion
- zoxide for smarter directory navigation
- Python 3 from Homebrew
- Android SDK platform-tools in PATH
- JAVA_HOME points to Android Studio's JBR

**Useful aliases:**
- `c` - clear terminal
- `ni` - npm install
- `ns` - npm start
- `python` - Python 3 from Homebrew
- `py` - python3
- `gacp` - git add, commit with "progress" message, and push
- `cld` - claude CLI shortcut
- `clda` - claude --dangerously-skip-permissions
- `clds` - claude with sonnet model
- `cldo` - claude with opus model
- `upd` - Update Homebrew packages and docker-compose services
- `gemini` - Gemini CLI with auto-yes flag
- `fabric` - fabric-ai alias

**Integrations:**
- Docker CLI completions
- Kiro terminal shell integration
- zoxide for smarter cd command
- Local bin directory (`~/.local/bin`) in PATH

## Common Development Patterns

### Exit Codes
Scripts follow a consistent exit code pattern:
- 0: Success
- 1: General error
- 2: Invalid input/missing dependency
- 3: Network error
- 4: Installation/update failed
- 5: Disk space error (install script only)

### Logging Standards
All enhanced scripts use standardized logging:
- `log_info()` - General information messages
- `log_verbose()` - Debug output (enabled with `-v` or `--verbose`)
- `log_error()` - Error messages (stderr)
- `log_warning()` - Warning messages (stderr)
- `log_success()` - Success messages (used in backup-ai-settings.zsh)

## Testing Scripts

To test scripts safely:
1. Use `--dry-run` flag where available to preview actions
2. Use `--verbose` for detailed execution logging
3. Test with `--help` to verify command-line interface

## macOS-Specific Considerations

- Scripts are tailored for macOS environment
- Apple Silicon (M1/M2) vs Intel chip detection for Homebrew paths
- Uses `open` command for launching applications
- Zsh is the default shell on macOS (all .zsh scripts)

## The Library (Skills & Agents Catalog)

A meta-skill for managing and distributing skills, agents, and prompts across devices and projects.

**Locations:**
- Source: `/Users/guy/dev/tools/the-library`
- Installed (global slash command): `~/.claude/skills/library/`
- Catalog: `~/.claude/skills/library/library.yaml`

**Where skills are stored:**
- Global skills: `~/.claude/skills/<skill-name>/`
- Project-local skills: `.claude/skills/<skill-name>/`
- Global agents: `~/.claude/agents/`
- Global prompts/commands: `~/.claude/commands/`

**Usage in any Claude Code session:**
```
/library list                    # Show all catalog entries with install status
/library use <name>              # Pull a skill from source into local directory
/library use <name> install globally  # Install to ~/.claude/skills/
/library add <details>           # Register a new skill/agent/prompt in the catalog
/library push <name>             # Push local changes back to source repo
/library sync                    # Re-pull all installed items from source
/library search <keyword>        # Find entries by name or description
```

**Current catalog entries** (see `~/.claude/skills/library/library.yaml`):
- `gws` - Gmail, Google Drive, Google Calendar via gws CLI
- `skill-creator` - Create, modify, and evaluate skills
- `todoist` - Todoist task management via td CLI
- `walmart-cart` - Add items to Walmart cart via browser automation

**Terminal shortcuts** (from `/Users/guy/dev/tools/the-library/justfile`):
```bash
just list          # List catalog
just use <name>    # Pull a skill
just push <name>   # Push changes back to source
just sync          # Re-pull all installed items
just search <kw>   # Find by name or description
```

## Additional Resources

### Claude Code Plugin Marketplaces

#### wshobson/agents
Production-ready marketplace of 63 focused plugins containing 85 specialized AI agents, 47 agent skills, and 44 development tools for intelligent automation and multi-agent orchestration.

- GitHub: https://github.com/wshobson/agents
- Offers domain expertise across 23 categories (development, infrastructure, security, AI/ML, business operations)
- Emphasizes modularity and token efficiency with granular, focused plugins
- Agents strategically assigned to Claude Haiku (fast tasks) or Claude Sonnet (complex reasoning)

#### jeremylongshore/claude-code-plugins-plus
Comprehensive marketplace with 253 production-ready Claude Code plugins for automation, development, and AI workflows.

- GitHub: https://github.com/jeremylongshore/claude-code-plugins-plus
- Web: https://claudecodeplugins.io
- 185 plugins with Agent Skills v1.2.0 support
- 100% compliant with Anthropic's 2025 Skills schema
- Categories include DevOps, Security, AI/ML, Database, Testing, and Business Tools
- One-command installation: `/plugin install [plugin-name]@claude-code-plugins-plus`
- Tool permission system and comprehensive activation guides
