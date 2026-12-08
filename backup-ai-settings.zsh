#!/usr/bin/env zsh

# backup-ai-settings.zsh
# Backs up Claude Code, Gemini Antigravity (CLI + global config), shared ~/.agents skills,
# and Rex terminal settings to a timestamped zip file.

set -euo pipefail

# Logging functions
log_info() {
    echo "[INFO] $*"
}

log_error() {
    echo "[ERROR] $*" >&2
}

log_success() {
    echo "[SUCCESS] $*"
}

log_warning() {
    echo "[WARNING] $*" >&2
}

# Show help message
# Inside a function $0 is the function name, so capture the script name here
SCRIPT_NAME=$(basename "$0")

show_help() {
    cat << EOF
Usage: ${SCRIPT_NAME} [OPTIONS]

Backs up Claude Code, Gemini Antigravity (CLI & ~/.gemini/config), shared global skills
(~/.agents), and Rex terminal settings to a zip file in the data/ directory.

Backs up essential settings for Claude Code, Gemini Antigravity, and Rex on a new Mac:
  Claude Code:
    - ~/.claude/settings.json     (hooks, statusline, preferences)
    - ~/.claude/CLAUDE.md         (global instructions for Claude Code)
    - ~/.claude/statusline-*.sh   (custom statusline scripts)
    - ~/.claude/commands/         (personal slash commands, if present)
    - ~/.claude/skills/           (personal skills, if present)
    - ~/.claude/agents/           (custom agents, if present)
    - ~/.claude/plugins/          (installed plugins and marketplaces, if present)

  Note: ~/.claude.json is intentionally excluded. It stores MCP server
  credentials and other API keys/tokens in plaintext, so it is not safe
  to bundle into a backup that may be copied elsewhere (e.g. git).

  Shared Global Skills:
    - ~/.agents/skills/           (canonical cross-agent skills, e.g. browser-feedback-loop, rex)
    - ~/.agents/.skill-lock.json  (skill lock metadata, if present)
    - ~/.local/bin/*              (only symlinks pointing into ~/.agents/skills/)

  Custom automation (stored under .custom-backup/ so a plain unzip never activates it):
    - ~/.local/bin/{ask,q,imessage-gate,kanban-gate,mac-gate,vault-gate}
                                  (plain scripts only: no binaries, no symlinks)
    - ~/Library/LaunchAgents/{com.guy.backlog-loop,com.happypuppy.kanban,com.rhtrade.*,
                              local.pi-backup.rest-server}.plist
                                  (explicit allowlist; third-party agents are never copied)

  Gemini Antigravity CLI & Global Customizations:
    - ~/.gemini/antigravity-cli/settings.json     (main CLI configuration file)
    - ~/.gemini/antigravity-cli/keybindings.json  (custom shortcut keybindings, if present)
    - ~/.gemini/antigravity-cli/bin/              (custom scripts such as statusline.py; excludes webm_encoder)
    - ~/.gemini/antigravity-cli/commands/         (personal slash commands, if present)
    - ~/.gemini/antigravity-cli/skills/           (personal skills, if present)
    - ~/.gemini/antigravity-cli/agents/           (custom agents, if present)
    - ~/.gemini/antigravity-cli/plugins/          (installed plugins, if present)
    - ~/.gemini/config/config.json                (enabled Antigravity plugins & user settings)
    - ~/.gemini/config/mcp_config.json            (global MCP servers config)
    - ~/.gemini/config/hooks.json                 (global lifecycle hooks, if present)
    - ~/.gemini/config/{skills,plugins,rules}.json (explicit customization manifests, if present)
    - ~/.gemini/config/skills/                    (global Antigravity skills)
    - ~/.gemini/config/rules/                     (global Antigravity rules, if present)
    - ~/.gemini/config/plugins/                   (installed Antigravity plugins)
    - ~/.gemini/config/sidecars/                  (sidecar configs, if present)
    - ~/.gemini/GEMINI.md                         (global Gemini/Antigravity user rules)
    - ~/.gemini/agents/                           (global custom subagents, if present)
    - ~/.gemini/commands/                         (global custom slash commands, if present)
    - ~/.gemini/skills/                           (top-level Gemini skills, if present)

  Rex Terminal:
    - ~/.config/rex/                              (init.lua, agent-session-start.sh, helper modules)
    - com.superlogical.rex preferences            (filtered portable macOS plist, excluding ephemeral state)
    - Remote Rex hosts                            (hosts.json, if any remote hosts are configured)

Options:
  -o, --output FILE     Custom output filename in current directory (default: data/ai-settings-TIMESTAMP.zip)
  -v, --verbose         Verbose output
  -h, --help            Show this help message

Examples:
  ${SCRIPT_NAME}                                   # Create timestamped backup in data/
  ${SCRIPT_NAME} -o my-ai-backup.zip               # Custom filename in current directory
  ${SCRIPT_NAME} --verbose                         # Show detailed output

Restoring from backup:
  Recommended (rewrites home paths and preserves symlinks):
    ./restore-ai-settings.zsh data/ai-settings-TIMESTAMP.zip

  Or extract directly to your home directory:
    unzip data/ai-settings-TIMESTAMP.zip -d ~

Exit codes:
  0 - Success
  1 - General error
  2 - Missing settings (neither Claude, Antigravity, nor ~/.agents settings found)
  3 - Zip creation failed

EOF
}

# Parse command-line arguments
VERBOSE=false
OUTPUT_FILE=""

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        -o|--output)
            if [[ $# -lt 2 ]]; then
                log_error "$1 requires a filename argument"
                exit 1
            fi
            OUTPUT_FILE="$2"
            shift 2
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Function for verbose logging
log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

# Create a relative symlink inside TEMP_DIR pointing from $link_dir/$name to $TEMP_DIR/$rel_target
# Using relative symlinks makes `unzip` work cleanly on macOS (which rejects absolute symlink targets)
# and stays portable across different usernames / $HOME directories automatically.
make_relative_staged_symlink() {
    local link_dir="$1"
    local name="$2"
    local target_abs="$3"
    local rel_from_home="${target_abs#$HOME/}"
    local staged_target="$TEMP_DIR/$rel_from_home"
    local rel_link
    rel_link="$(python3 -c 'import os, sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' "$staged_target" "$link_dir")"
    ln -s "$rel_link" "$link_dir/$name"
}

# Copy a skills directory while:
#   - preserving symlinks that point inside ~/.agents/ as portable relative symlinks
#   - dereferencing symlinks that point outside ~/.agents/ (e.g. ~/dev/...) so skills remain self-contained
#   - excluding .git/ and __pycache__/
copy_skills_dir() {
    local src_dir="$1"
    local dst_dir="$2"

    mkdir -p "$dst_dir"

    local entry name target resolved
    for entry in "$src_dir"/*(ND); do
        name="${entry:t}"
        if [[ -L "$entry" ]]; then
            target="$(readlink "$entry")"
            resolved="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$entry")"
            if [[ "$resolved" == "$HOME/.agents/"* ]]; then
                log_verbose "Preserving relative symlink to ~/.agents: $name -> $resolved"
                make_relative_staged_symlink "$dst_dir" "$name" "$resolved"
            elif [[ -e "$entry" ]]; then
                log_verbose "Dereferencing external skill symlink: $name -> $target"
                if [[ -d "$entry" ]]; then
                    mkdir -p "$dst_dir/$name"
                    rsync -aL --exclude='.git/' --exclude='__pycache__/' --exclude='*.pyc' "$entry/" "$dst_dir/$name/"
                else
                    cp -L "$entry" "$dst_dir/$name"
                fi
            else
                log_verbose "Skipping broken skill symlink: $name -> $target"
            fi
        elif [[ -d "$entry" ]]; then
            mkdir -p "$dst_dir/$name"
            rsync -a --exclude='.git/' --exclude='__pycache__/' --exclude='*.pyc' "$entry/" "$dst_dir/$name/"
        else
            cp -a "$entry" "$dst_dir/$name"
        fi
    done
}

# Allowlists for custom automation (explicit names only, never "everything else")
CUSTOM_BIN_SCRIPTS=(ask q imessage-gate kanban-gate mac-gate vault-gate)
CUSTOM_LAUNCH_AGENTS=(com.guy.backlog-loop.plist com.happypuppy.kanban.plist 'com.rhtrade.*.plist' local.pi-backup.rest-server.plist)

# Define paths to essential Claude Code settings
CLAUDE_SETTINGS="$HOME/.claude/settings.json"
CLAUDE_MD="$HOME/.claude/CLAUDE.md"
CLAUDE_DIR="$HOME/.claude"

# Define paths to shared global skills
AGENTS_DIR="$HOME/.agents"

# Define paths to essential Antigravity / Gemini settings
GEMINI_DIR="$HOME/.gemini"
GEMINI_CONFIG_DIR="$HOME/.gemini/config"
ANTIGRAVITY_SETTINGS="$HOME/.gemini/antigravity-cli/settings.json"
ANTIGRAVITY_KEYBINDINGS="$HOME/.gemini/antigravity-cli/keybindings.json"
ANTIGRAVITY_DIR="$HOME/.gemini/antigravity-cli"

# Define paths to Rex terminal settings
REX_CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/rex"
REX_PLIST_SRC="$HOME/Library/Preferences/com.superlogical.rex.plist"

# Check if any settings exist
FOUND_SETTINGS=false

# Check Claude
if [[ -f "$CLAUDE_SETTINGS" ]]; then
    log_verbose "Found Claude settings: $CLAUDE_SETTINGS"
    FOUND_SETTINGS=true
fi
if [[ -f "$CLAUDE_MD" ]]; then
    log_verbose "Found global CLAUDE.md: $CLAUDE_MD"
    FOUND_SETTINGS=true
fi

# Check shared ~/.agents skills
if [[ -d "$AGENTS_DIR/skills" ]]; then
    log_verbose "Found shared global skills: $AGENTS_DIR/skills"
    FOUND_SETTINGS=true
fi

# Check Antigravity / Gemini
if [[ -f "$ANTIGRAVITY_SETTINGS" ]]; then
    log_verbose "Found Antigravity settings: $ANTIGRAVITY_SETTINGS"
    FOUND_SETTINGS=true
fi
if [[ -f "$ANTIGRAVITY_KEYBINDINGS" ]]; then
    log_verbose "Found Antigravity keybindings: $ANTIGRAVITY_KEYBINDINGS"
    FOUND_SETTINGS=true
fi
if [[ -d "$ANTIGRAVITY_DIR/bin" ]]; then
    log_verbose "Found Antigravity bin directory: $ANTIGRAVITY_DIR/bin"
    FOUND_SETTINGS=true
fi
if [[ -d "$GEMINI_CONFIG_DIR" ]]; then
    log_verbose "Found Antigravity global config directory: $GEMINI_CONFIG_DIR"
    FOUND_SETTINGS=true
fi
if [[ -f "$GEMINI_DIR/GEMINI.md" ]]; then
    log_verbose "Found global GEMINI.md: $GEMINI_DIR/GEMINI.md"
    FOUND_SETTINGS=true
fi

# Check Rex
if [[ -d "$REX_CONFIG_DIR" ]]; then
    log_verbose "Found Rex config directory: $REX_CONFIG_DIR"
    FOUND_SETTINGS=true
fi
if [[ -f "$REX_PLIST_SRC" ]]; then
    log_verbose "Found Rex macOS preferences: $REX_PLIST_SRC"
    FOUND_SETTINGS=true
fi

if [[ "$FOUND_SETTINGS" == false ]]; then
    log_error "No essential settings found for Claude Code, Gemini Antigravity, ~/.agents, or Rex"
    log_error "Expected to find ~/.claude/, ~/.gemini/antigravity-cli/, ~/.gemini/config/, ~/.agents/skills/, or ~/.config/rex/"
    exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Generate output filename if not provided
if [[ -z "$OUTPUT_FILE" ]]; then
    TIMESTAMP=$(date +%Y%m%d-%H%M%S)
    OUTPUT_FILE="ai-settings-${TIMESTAMP}.zip"

    # When using default filename, create and use data/ directory next to this script
    DATA_DIR="$SCRIPT_DIR/data"
    if [[ ! -d "$DATA_DIR" ]]; then
        log_verbose "Creating data directory: $DATA_DIR"
        mkdir -p "$DATA_DIR"
    fi
    OUTPUT_PATH="$DATA_DIR/$OUTPUT_FILE"
else
    # User provided custom filename
    # Ensure .zip extension
    if [[ "$OUTPUT_FILE" != *.zip ]]; then
        OUTPUT_FILE="${OUTPUT_FILE}.zip"
    fi

    # Check if OUTPUT_FILE is already an absolute path
    if [[ "$OUTPUT_FILE" == /* ]]; then
        OUTPUT_PATH="$OUTPUT_FILE"
    else
        OUTPUT_PATH="$(pwd)/${OUTPUT_FILE}"
    fi
fi

log_info "Backing up settings..."
log_verbose "Output file: $OUTPUT_PATH"

# Create temporary directory for organizing files
TEMP_DIR=$(mktemp -d)
trap "rm -rf '$TEMP_DIR'" EXIT

log_verbose "Using temporary directory: $TEMP_DIR"

# ----------------- Copy Claude Code Files -----------------
if [[ -f "$CLAUDE_SETTINGS" || -f "$CLAUDE_MD" || -d "$CLAUDE_DIR/commands" || -d "$CLAUDE_DIR/skills" || -d "$CLAUDE_DIR/agents" || -d "$CLAUDE_DIR/plugins" ]]; then
    mkdir -p "$TEMP_DIR/.claude"
fi

if [[ -f "$CLAUDE_SETTINGS" ]]; then
    log_verbose "Copying Claude settings.json"
    cp "$CLAUDE_SETTINGS" "$TEMP_DIR/.claude/settings.json"
fi

if [[ -f "$CLAUDE_MD" ]]; then
    log_verbose "Copying CLAUDE.md"
    cp "$CLAUDE_MD" "$TEMP_DIR/.claude/CLAUDE.md"
fi

# Copy statusline scripts if they exist
STATUSLINE_SCRIPTS=("$CLAUDE_DIR"/statusline-*.sh(N))
if [[ ${#STATUSLINE_SCRIPTS[@]} -gt 0 ]]; then
    log_verbose "Copying Claude statusline scripts"
    cp "${STATUSLINE_SCRIPTS[@]}" "$TEMP_DIR/.claude/"
fi

# Copy personal slash commands directory if it exists
if [[ -d "$CLAUDE_DIR/commands" ]]; then
    log_verbose "Copying Claude personal slash commands"
    cp -R "$CLAUDE_DIR/commands" "$TEMP_DIR/.claude/commands"
fi

# Copy personal skills directory if it exists
if [[ -d "$CLAUDE_DIR/skills" ]]; then
    log_verbose "Copying Claude personal skills"
    copy_skills_dir "$CLAUDE_DIR/skills" "$TEMP_DIR/.claude/skills"
fi

# Copy custom agents directory if it exists
if [[ -d "$CLAUDE_DIR/agents" ]]; then
    log_verbose "Copying Claude custom agents"
    cp -R "$CLAUDE_DIR/agents" "$TEMP_DIR/.claude/agents"
fi

# Copy plugins directory if it exists (excluding cache, git history, build artifacts)
if [[ -d "$CLAUDE_DIR/plugins" ]]; then
    log_verbose "Copying Claude installed plugins and marketplaces"
    mkdir -p "$TEMP_DIR/.claude/plugins"
    rsync -a \
        --exclude='cache/' \
        --exclude='.git/' \
        --exclude='node_modules/' \
        --exclude='backups/*.db' \
        --exclude='marketplace/public/fonts/' \
        --exclude='archive/releases/' \
        --exclude='pnpm-lock.yaml' \
        "$CLAUDE_DIR/plugins/" "$TEMP_DIR/.claude/plugins/"
fi

# ----------------- Copy Shared Global Skills (~/.agents) -----------------
if [[ -d "$AGENTS_DIR/skills" || -f "$AGENTS_DIR/.skill-lock.json" ]]; then
    mkdir -p "$TEMP_DIR/.agents"
fi

if [[ -d "$AGENTS_DIR/skills" ]]; then
    log_verbose "Copying shared global skills (~/.agents/skills)"
    mkdir -p "$TEMP_DIR/.agents/skills"
    rsync -a \
        --exclude='.git/' \
        --exclude='__pycache__/' \
        --exclude='*.pyc' \
        "$AGENTS_DIR/skills/" "$TEMP_DIR/.agents/skills/"
fi

if [[ -f "$AGENTS_DIR/.skill-lock.json" ]]; then
    log_verbose "Copying ~/.agents/.skill-lock.json"
    cp "$AGENTS_DIR/.skill-lock.json" "$TEMP_DIR/.agents/.skill-lock.json"
fi

# Back up ~/.local/bin symlinks that point into ~/.agents/skills/ (e.g. chrome-debug, browser-ctl)
if [[ -d "$HOME/.local/bin" ]]; then
    for bin_entry in "$HOME/.local/bin"/*(N); do
        if [[ -L "$bin_entry" ]]; then
            bin_resolved="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$bin_entry")"
            if [[ "$bin_resolved" == "$HOME/.agents/skills/"* ]]; then
                log_verbose "Preserving skill CLI symlink: ~/.local/bin/${bin_entry:t} -> $bin_resolved"
                mkdir -p "$TEMP_DIR/.local/bin"
                make_relative_staged_symlink "$TEMP_DIR/.local/bin" "${bin_entry:t}" "$bin_resolved"
            fi
        fi
    done
fi

# ----------------- Copy custom ~/.local/bin scripts and LaunchAgents -----------------
# Only allowlisted names, only regular files (symlinks are skipped), and for bin only text
# scripts that start with a "#!" line (compiled binaries are skipped). Kept under .custom-backup/
# instead of mirroring ~/.local/bin and ~/Library/LaunchAgents: restore-ai-settings.zsh copies those
# with per-file safety, and unzipping into ~ must not drop a plist where launchd would load it.
for custom_name in "${CUSTOM_BIN_SCRIPTS[@]}"; do
    custom_src="$HOME/.local/bin/$custom_name"
    if [[ -L "$custom_src" || ! -f "$custom_src" ]]; then
        continue
    fi
    if [[ "$(head -c 2 "$custom_src")" != "#!" ]]; then
        log_verbose "Skipping non-script ~/.local/bin/$custom_name"
        continue
    fi
    log_verbose "Copying custom script: ~/.local/bin/$custom_name"
    mkdir -p "$TEMP_DIR/.custom-backup/bin"
    cp -p "$custom_src" "$TEMP_DIR/.custom-backup/bin/$custom_name"
done

for custom_pattern in "${CUSTOM_LAUNCH_AGENTS[@]}"; do
    for custom_src in "$HOME/Library/LaunchAgents"/${~custom_pattern}(N); do
        if [[ -L "$custom_src" || ! -f "$custom_src" ]]; then
            continue
        fi
        log_verbose "Copying custom LaunchAgent: ${custom_src:t}"
        mkdir -p "$TEMP_DIR/.custom-backup/LaunchAgents"
        cp -p "$custom_src" "$TEMP_DIR/.custom-backup/LaunchAgents/${custom_src:t}"
    done
done

# ----------------- Copy Antigravity CLI Files (~/.gemini/antigravity-cli) -----------------
if [[ -f "$ANTIGRAVITY_SETTINGS" || -f "$ANTIGRAVITY_KEYBINDINGS" || -d "$ANTIGRAVITY_DIR/bin" || -d "$ANTIGRAVITY_DIR/commands" || -d "$ANTIGRAVITY_DIR/skills" || -d "$ANTIGRAVITY_DIR/agents" || -d "$ANTIGRAVITY_DIR/plugins" ]]; then
    mkdir -p "$TEMP_DIR/.gemini/antigravity-cli"
fi

if [[ -f "$ANTIGRAVITY_SETTINGS" ]]; then
    log_verbose "Copying Antigravity settings.json"
    cp "$ANTIGRAVITY_SETTINGS" "$TEMP_DIR/.gemini/antigravity-cli/settings.json"
fi

if [[ -f "$ANTIGRAVITY_KEYBINDINGS" ]]; then
    log_verbose "Copying Antigravity keybindings.json"
    cp "$ANTIGRAVITY_KEYBINDINGS" "$TEMP_DIR/.gemini/antigravity-cli/keybindings.json"
fi

if [[ -d "$ANTIGRAVITY_DIR/bin" ]]; then
    log_verbose "Copying Antigravity bin directory (excluding webm_encoder binary)"
    mkdir -p "$TEMP_DIR/.gemini/antigravity-cli/bin"
    rsync -a --exclude='webm_encoder' "$ANTIGRAVITY_DIR/bin/" "$TEMP_DIR/.gemini/antigravity-cli/bin/"
fi

if [[ -d "$ANTIGRAVITY_DIR/commands" ]]; then
    log_verbose "Copying Antigravity personal slash commands"
    cp -R "$ANTIGRAVITY_DIR/commands" "$TEMP_DIR/.gemini/antigravity-cli/commands"
fi

if [[ -d "$ANTIGRAVITY_DIR/skills" ]]; then
    log_verbose "Copying Antigravity CLI personal skills"
    copy_skills_dir "$ANTIGRAVITY_DIR/skills" "$TEMP_DIR/.gemini/antigravity-cli/skills"
fi

if [[ -d "$ANTIGRAVITY_DIR/agents" ]]; then
    log_verbose "Copying Antigravity custom agents"
    cp -R "$ANTIGRAVITY_DIR/agents" "$TEMP_DIR/.gemini/antigravity-cli/agents"
fi

if [[ -d "$ANTIGRAVITY_DIR/plugins" ]]; then
    log_verbose "Copying Antigravity CLI installed plugins"
    mkdir -p "$TEMP_DIR/.gemini/antigravity-cli/plugins"
    rsync -a \
        --exclude='cache/' \
        --exclude='.git/' \
        --exclude='node_modules/' \
        --exclude='backups/*.db' \
        --exclude='marketplace/public/fonts/' \
        --exclude='archive/releases/' \
        --exclude='pnpm-lock.yaml' \
        "$ANTIGRAVITY_DIR/plugins/" "$TEMP_DIR/.gemini/antigravity-cli/plugins/"
fi

# ----------------- Copy Antigravity Global Config (~/.gemini/config) -----------------
if [[ -d "$GEMINI_CONFIG_DIR" ]]; then
    mkdir -p "$TEMP_DIR/.gemini/config"

    for cfg_file in config.json mcp_config.json hooks.json skills.json plugins.json rules.json; do
        if [[ -f "$GEMINI_CONFIG_DIR/$cfg_file" ]]; then
            log_verbose "Copying Antigravity config/$cfg_file"
            cp "$GEMINI_CONFIG_DIR/$cfg_file" "$TEMP_DIR/.gemini/config/$cfg_file"
        fi
    done

    if [[ -d "$GEMINI_CONFIG_DIR/skills" ]]; then
        log_verbose "Copying Antigravity global skills (~/.gemini/config/skills)"
        copy_skills_dir "$GEMINI_CONFIG_DIR/skills" "$TEMP_DIR/.gemini/config/skills"
    fi

    if [[ -d "$GEMINI_CONFIG_DIR/rules" ]]; then
        log_verbose "Copying Antigravity global rules (~/.gemini/config/rules)"
        cp -R "$GEMINI_CONFIG_DIR/rules" "$TEMP_DIR/.gemini/config/rules"
    fi

    if [[ -d "$GEMINI_CONFIG_DIR/plugins" ]]; then
        log_verbose "Copying Antigravity global plugins (~/.gemini/config/plugins)"
        mkdir -p "$TEMP_DIR/.gemini/config/plugins"
        rsync -a \
            --exclude='cache/' \
            --exclude='.git/' \
            --exclude='node_modules/' \
            --exclude='__pycache__/' \
            "$GEMINI_CONFIG_DIR/plugins/" "$TEMP_DIR/.gemini/config/plugins/"
    fi

    if [[ -d "$GEMINI_CONFIG_DIR/sidecars" ]]; then
        log_verbose "Copying Antigravity sidecars (~/.gemini/config/sidecars)"
        mkdir -p "$TEMP_DIR/.gemini/config/sidecars"
        rsync -a --exclude='.git/' "$GEMINI_CONFIG_DIR/sidecars/" "$TEMP_DIR/.gemini/config/sidecars/"
    fi
fi

# ----------------- Copy Gemini / Antigravity Root Customizations (~/.gemini) -----------------
if [[ -f "$GEMINI_DIR/GEMINI.md" || -d "$GEMINI_DIR/agents" || -d "$GEMINI_DIR/commands" || -d "$GEMINI_DIR/skills" ]]; then
    mkdir -p "$TEMP_DIR/.gemini"
fi

if [[ -f "$GEMINI_DIR/GEMINI.md" ]]; then
    log_verbose "Copying global ~/.gemini/GEMINI.md"
    cp "$GEMINI_DIR/GEMINI.md" "$TEMP_DIR/.gemini/GEMINI.md"
fi

if [[ -d "$GEMINI_DIR/agents" ]]; then
    log_verbose "Copying global ~/.gemini/agents"
    cp -R "$GEMINI_DIR/agents" "$TEMP_DIR/.gemini/agents"
fi

if [[ -d "$GEMINI_DIR/commands" ]]; then
    log_verbose "Copying global ~/.gemini/commands"
    cp -R "$GEMINI_DIR/commands" "$TEMP_DIR/.gemini/commands"
fi

if [[ -d "$GEMINI_DIR/skills" ]]; then
    log_verbose "Copying global ~/.gemini/skills"
    copy_skills_dir "$GEMINI_DIR/skills" "$TEMP_DIR/.gemini/skills"
fi

# ----------------- Copy Rex Terminal Settings -----------------
if [[ -d "$REX_CONFIG_DIR" ]]; then
    log_verbose "Copying Rex config directory ($REX_CONFIG_DIR)"
    mkdir -p "$TEMP_DIR/.config/rex"
    rsync -a \
        --exclude='.git/' \
        --exclude='__pycache__/' \
        --exclude='*.pyc' \
        --exclude='.DS_Store' \
        "$REX_CONFIG_DIR/" "$TEMP_DIR/.config/rex/"
fi

# Export portable macOS Rex desktop preferences (filtered XML plist)
# Excludes machine-specific, cached, and ephemeral state (e.g. Workspace.programActivitySeen,
# Workspace.lastFocusedSession, rex.local-server.*, RexSync.*, window frames, Sparkle runtime state).
if [[ -f "$REX_PLIST_SRC" ]]; then
    log_verbose "Exporting portable Rex macOS preferences from $REX_PLIST_SRC"
    mkdir -p "$TEMP_DIR/.rex-backup"
    if python3 - "$REX_PLIST_SRC" "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" <<'PY'
import plistlib
import sys

src, dst = sys.argv[1], sys.argv[2]

EXCLUDED_EXACT = {
    "Workspace.programActivitySeen",
    "Workspace.lastFocusedSession",
    "SUHasLaunchedBefore",
    "SULastCheckTime",
    "SUUpdateGroupIdentifier",
    "rex.sync.hosts-migrated.v1",
}
EXCLUDED_PREFIXES = (
    "NSWindow Frame ",
    "NS",
    "Apple",
    "rex.local-server.",
    "RexSync.",
)

with open(src, "rb") as f:
    data = plistlib.load(f)

filtered = {
    k: v
    for k, v in data.items()
    if k not in EXCLUDED_EXACT and not any(k.startswith(p) for p in EXCLUDED_PREFIXES)
}

if filtered:
    with open(dst, "wb") as f:
        plistlib.dump(filtered, f, fmt=plistlib.FMT_XML, sort_keys=True)
PY
    then
        if [[ -f "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" ]]; then
            log_verbose "Saved filtered Rex preferences plist"
        fi
    else
        log_warning "Failed to export Rex macOS preferences"
    fi
fi

# Export configured remote Rex hosts (if rex CLI is available and any hosts exist)
REX_BIN=""
if command -v rex &>/dev/null; then
    REX_BIN="$(command -v rex)"
elif [[ -x "$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex" ]]; then
    REX_BIN="$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
fi

if [[ -n "$REX_BIN" ]]; then
    log_verbose "Checking Rex remote hosts via $REX_BIN"
    REX_HOSTS_JSON="$("$REX_BIN" hosts list --json --timeout 2s 2>/dev/null || true)"
    if [[ -n "$REX_HOSTS_JSON" ]]; then
        mkdir -p "$TEMP_DIR/.rex-backup"
        if python3 - "$REX_HOSTS_JSON" "$TEMP_DIR/.rex-backup/hosts.json" <<'PY'
import json
import sys

raw, dst = sys.argv[1], sys.argv[2]
data = json.loads(raw)
hosts = data.get("hosts") or []
if hosts:
    with open(dst, "w", encoding="utf-8") as f:
        json.dump({"hosts": hosts}, f, indent=2)
        f.write("\n")
PY
        then
            if [[ -f "$TEMP_DIR/.rex-backup/hosts.json" ]]; then
                log_verbose "Saved Rex remote hosts to .rex-backup/hosts.json"
            fi
        else
            log_warning "Failed to parse Rex hosts output"
        fi
    fi
fi

# Remove empty .rex-backup directory if neither plist nor hosts were written
if [[ -d "$TEMP_DIR/.rex-backup" ]] && [[ -z "$(ls -A "$TEMP_DIR/.rex-backup")" ]]; then
    rmdir "$TEMP_DIR/.rex-backup"
fi

# Sanitize any symlinks staged in $TEMP_DIR before zipping.
# macOS `unzip` rejects zip entries with absolute symlink targets or relative targets
# that escape the archive root ("symlink error: Permission denied").
# For every such symlink:
#   - If its target is also staged inside $TEMP_DIR, rewrite it to a portable relative symlink.
#   - Otherwise, dereference existing targets so the backup stays self-contained.
#   - Drop broken symlinks so they cannot break extraction.
log_verbose "Sanitizing staged symlinks for macOS unzip compatibility..."
python3 - "$TEMP_DIR" "$HOME" "$VERBOSE" <<'PY'
import os
import shutil
import sys

temp_dir = os.path.realpath(sys.argv[1])
home_dir = os.path.realpath(sys.argv[2])
verbose = sys.argv[3] == "true"

def log_v(msg: str) -> None:
    if verbose:
        print(f"[VERBOSE] {msg}")

def is_within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:
        return False

def sanitize_link(link_path: str) -> None:
    raw_target = os.readlink(link_path)
    link_parent = os.path.dirname(link_path)
    rel_link_path = os.path.relpath(link_path, temp_dir)

    if not os.path.isabs(raw_target):
        norm_target = os.path.normpath(os.path.join(link_parent, raw_target))
        if is_within(norm_target, temp_dir):
            return
        # Relative symlink escaping $TEMP_DIR: resolve against the corresponding path in $HOME
        orig_parent = os.path.join(home_dir, os.path.relpath(link_parent, temp_dir))
        candidate = os.path.normpath(os.path.join(orig_parent, raw_target))
    else:
        candidate = raw_target

    real_target = os.path.realpath(candidate)

    # 1. If target is inside $HOME and staged inside $TEMP_DIR, rewrite to a portable relative symlink
    if is_within(real_target, home_dir):
        rel_from_home = os.path.relpath(real_target, home_dir)
        staged_target = os.path.join(temp_dir, rel_from_home)
        if os.path.lexists(staged_target):
            new_rel = os.path.relpath(staged_target, link_parent)
            os.unlink(link_path)
            os.symlink(new_rel, link_path)
            log_v(f"Rewrote symlink to portable relative path: {rel_link_path} -> {new_rel}")
            return

    # 2. If target exists outside the archive, dereference it in place
    if os.path.exists(real_target):
        os.unlink(link_path)
        if os.path.isdir(real_target):
            shutil.copytree(
                real_target,
                link_path,
                symlinks=False,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
            )
        else:
            shutil.copy2(real_target, link_path)
        log_v(f"Dereferenced external symlink: {rel_link_path} -> {raw_target}")
        return

    # 3. Broken symlink pointing outside archive: remove so unzip cannot fail
    os.unlink(link_path)
    log_v(f"Removed broken external symlink: {rel_link_path} -> {raw_target}")

for dirpath, dirnames, filenames in os.walk(temp_dir, followlinks=False):
    # Check directory symlinks too (os.walk puts symlinked dirs in dirnames)
    for name in list(dirnames):
        full = os.path.join(dirpath, name)
        if os.path.islink(full):
            sanitize_link(full)
            if not os.path.isdir(full) or os.path.islink(full):
                dirnames.remove(name)
    for name in filenames:
        full = os.path.join(dirpath, name)
        if os.path.islink(full):
            sanitize_link(full)
PY

# Create zip file preserving staged symlinks (-y) (remove any stale archive first so old entries can't linger)
log_verbose "Creating zip archive..."
rm -f "$OUTPUT_PATH"
if ! (cd "$TEMP_DIR" && zip -ry "$OUTPUT_PATH" . > /dev/null 2>&1); then
    log_error "Failed to create zip archive"
    exit 3
fi

# Verify zip was created
if [[ ! -f "$OUTPUT_PATH" ]]; then
    log_error "Zip file was not created: $OUTPUT_PATH"
    exit 3
fi

# Get file size for display
FILE_SIZE=$(du -h "$OUTPUT_PATH" | cut -f1)

log_success "Settings backed up successfully"
log_info "Output: $OUTPUT_FILE ($FILE_SIZE)"

# Show contents if verbose
if [[ "$VERBOSE" == true ]]; then
    log_verbose "Archive contents:"
    unzip -l "$OUTPUT_PATH"
fi

exit 0
