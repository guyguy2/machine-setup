#!/usr/bin/env zsh

# restore-ai-settings.zsh
# Restores Claude Code, Gemini Antigravity (CLI + ~/.gemini/config), shared ~/.agents skills,
# and Rex terminal settings from a backup zip file and fixes absolute home directory paths and symlinks.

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

log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

# Name for the help text: inside a function $0 is the function name, so capture it here
SCRIPT_NAME=$(basename "$0")

# Show help message
show_help() {
    cat << EOF
Usage: ${SCRIPT_NAME} [OPTIONS] BACKUP_ZIP

Restores Claude Code, Gemini Antigravity (CLI & ~/.gemini/config), shared ~/.agents
skills, and Rex terminal settings (~/.config/rex/, macOS com.superlogical.rex preferences,
and remote hosts) from a backup zip file, or from a folder with the same layout (the ai-settings/
folder of the mac-backup repo). Automatically rewrites old home directory
prefixes in JSON settings, Rex scripts, and preserved symlinks.

Also restores the custom ~/.local/bin gate scripts (executable) and the custom LaunchAgents
plists into ~/Library/LaunchAgents. LaunchAgents are only copied, never loaded: launchd loads
them itself at the next login, and the commands to load them now are printed at the end.
A different existing file is first saved in ~/.local/bin.backup/ or ~/Library/LaunchAgents.backup/;
an identical one is left alone; a symlink in the way is skipped.

Arguments:
  BACKUP_ZIP            Path to the backup zip file (e.g. data/ai-settings-TIMESTAMP.zip)

Options:
  -v, --verbose         Verbose output
  -h, --help            Show this help message
  --dry-run             Show what would be restored and path replacements, without writing any files

Examples:
  ${SCRIPT_NAME} data/ai-settings-20260703-120000.zip
  ${SCRIPT_NAME} --dry-run data/ai-settings-20260703-120000.zip

Exit codes:
  0 - Success
  1 - General/argument error
  2 - Backup file not found or invalid
  3 - Extraction/Restoration failed

EOF
}

# Parse command-line arguments
VERBOSE=false
DRY_RUN=false
BACKUP_ZIP=""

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
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        -*)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
        *)
            if [[ -z "$BACKUP_ZIP" ]]; then
                BACKUP_ZIP="$1"
                shift
            else
                log_error "Multiple backup files specified: $BACKUP_ZIP and $1"
                exit 1
            fi
            ;;
    esac
done

if [[ -z "$BACKUP_ZIP" ]]; then
    log_error "No backup zip file specified."
    echo "Usage: $(basename "$0") [OPTIONS] BACKUP_ZIP"
    exit 1
fi

# Verify backup zip exists
if [[ ! -f "$BACKUP_ZIP" && ! -d "$BACKUP_ZIP" ]]; then
    log_error "Backup file not found: $BACKUP_ZIP"
    exit 2
fi

log_info "Analyzing backup: $BACKUP_ZIP"

# Create temporary directory for extraction
TEMP_DIR=$(mktemp -d)
trap "rm -rf '$TEMP_DIR'" EXIT

log_verbose "Using temporary directory: $TEMP_DIR"

# Extract to temp directory (unzip preserves symlinks archived with zip -y)
# A folder is copied so that path rewriting never touches the source
if [[ -d "$BACKUP_ZIP" ]]; then
    cp -a "$BACKUP_ZIP/." "$TEMP_DIR/"
elif ! unzip -q "$BACKUP_ZIP" -d "$TEMP_DIR"; then
    log_error "Failed to extract backup zip file"
    exit 3
fi

# Path correction logic
OLD_HOME=""
ANTIGRAVITY_SETTINGS_FILE="$TEMP_DIR/.gemini/antigravity-cli/settings.json"
ANTIGRAVITY_MCP_FILE="$TEMP_DIR/.gemini/config/mcp_config.json"
ANTIGRAVITY_AGENTAPI_FILE="$TEMP_DIR/.gemini/antigravity-cli/bin/agentapi"
CLAUDE_SETTINGS_FILE="$TEMP_DIR/.claude/settings.json"

# 1. Try to detect old home directory from Antigravity settings
if [[ -f "$ANTIGRAVITY_SETTINGS_FILE" ]]; then
    log_verbose "Checking Antigravity settings.json for old home directory..."
    OLD_HOME=$(grep -oE '"command": *"[^"]+/.gemini/antigravity-cli' "$ANTIGRAVITY_SETTINGS_FILE" | head -n 1 | sed -E 's/.*"command": *"([^"]+)\/.gemini\/antigravity-cli.*/\1/' || true)
fi

# 2. Fallback to Antigravity mcp_config.json
if [[ -z "$OLD_HOME" ]] && [[ -f "$ANTIGRAVITY_MCP_FILE" ]]; then
    log_verbose "Checking Antigravity mcp_config.json for old home directory..."
    OLD_HOME=$(grep -oE '"command": *"[^"]+/.local/bin/' "$ANTIGRAVITY_MCP_FILE" | head -n 1 | sed -E 's/.*"command": *"([^"]+)\/.local\/bin\/.*/\1/' || true)
fi

# 3. Fallback to Claude settings
if [[ -z "$OLD_HOME" ]] && [[ -f "$CLAUDE_SETTINGS_FILE" ]]; then
    log_verbose "Checking Claude settings.json for old home directory..."
    OLD_HOME=$(grep -oE '"command": *"[^"]+/.claude' "$CLAUDE_SETTINGS_FILE" | head -n 1 | sed -E 's/.*"command": *"([^"]+)\/.claude.*/\1/' || true)
fi

# 4. Fallback to any preserved symlink pointing into /.agents/
if [[ -z "$OLD_HOME" ]]; then
    local link_path link_target
    while IFS= read -r link_path; do
        [[ -z "$link_path" ]] && continue
        link_target="$(readlink "$link_path")"
        if [[ "$link_target" == *"/.agents/"* ]]; then
            OLD_HOME="${link_target%%/.agents/*}"
            break
        fi
    done < <(find "$TEMP_DIR" -type l 2>/dev/null)
fi

# 5. Fallback to Rex scripts/config (e.g. agent-session-start.sh)
if [[ -z "$OLD_HOME" && -d "$TEMP_DIR/.config/rex" ]]; then
    log_verbose "Checking Rex config for old home directory..."
    OLD_HOME="$(python3 - "$TEMP_DIR/.config/rex" <<'PY'
import os, re, sys

root = sys.argv[1]
pattern = re.compile(r'(/Users/[^/"\'\s]+|/home/[^/"\'\s]+)/(?:Library/Application Support/com\.superlogical\.rex|\.config/rex)')
for dirpath, _, filenames in os.walk(root):
    for name in sorted(filenames):
        if not name.endswith((".sh", ".zsh", ".lua")):
            continue
        path = os.path.join(dirpath, name)
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                m = pattern.search(f.read())
            if m:
                print(m.group(1))
                sys.exit(0)
        except OSError:
            pass
PY
)"
fi

# 6. Fallback to the custom LaunchAgents plists and gate scripts
if [[ -z "$OLD_HOME" && -d "$TEMP_DIR/.custom-backup" ]]; then
    log_verbose "Checking custom LaunchAgents and scripts for old home directory..."
    OLD_HOME=$(grep -rhoE '(/Users|/home)/[^/"<[:space:]]+' "$TEMP_DIR/.custom-backup/LaunchAgents" "$TEMP_DIR/.custom-backup/bin" 2>/dev/null | head -n 1 || true)
fi

if [[ -n "$OLD_HOME" ]]; then
    log_info "Detected old home directory prefix in backup: $OLD_HOME"
    if [[ "$OLD_HOME" != "$HOME" ]]; then
        log_info "Updating absolute paths and symlinks to match current home: $HOME"

        # Files that may contain absolute home paths
        FILES_TO_FIX=()
        [[ -f "$ANTIGRAVITY_SETTINGS_FILE" ]] && FILES_TO_FIX+=("$ANTIGRAVITY_SETTINGS_FILE")
        [[ -f "$ANTIGRAVITY_MCP_FILE" ]] && FILES_TO_FIX+=("$ANTIGRAVITY_MCP_FILE")
        [[ -f "$ANTIGRAVITY_AGENTAPI_FILE" ]] && FILES_TO_FIX+=("$ANTIGRAVITY_AGENTAPI_FILE")
        [[ -f "$CLAUDE_SETTINGS_FILE" ]] && FILES_TO_FIX+=("$CLAUDE_SETTINGS_FILE")
        if [[ -d "$TEMP_DIR/.config/rex" ]]; then
            while IFS= read -r rex_file; do
                [[ -n "$rex_file" ]] && FILES_TO_FIX+=("$rex_file")
            done < <(find "$TEMP_DIR/.config/rex" -type f \( -name '*.sh' -o -name '*.zsh' -o -name '*.lua' \) 2>/dev/null)
        fi

        if [[ -d "$TEMP_DIR/.custom-backup" ]]; then
            while IFS= read -r custom_file; do
                [[ -n "$custom_file" ]] && FILES_TO_FIX+=("$custom_file")
            done < <(find "$TEMP_DIR/.custom-backup" -type f 2>/dev/null)
        fi

        esc_old=${OLD_HOME//\\/\\\\}
        esc_old=${esc_old//|/\\|}
        esc_old=${esc_old//\./\\.}
        esc_old=${esc_old//\*/\\*}
        esc_old=${esc_old//\[/\\[}
        esc_old=${esc_old//\]/\\]}
        esc_old=${esc_old//^/\\^}
        esc_old=${esc_old//\$/\\$}
        esc_new=${HOME//\\/\\\\}
        esc_new=${esc_new//|/\\|}
        esc_new=${esc_new//&/\\&}
        for cfg_file in "${FILES_TO_FIX[@]}"; do
            log_verbose "Fixing paths in ${cfg_file#$TEMP_DIR/}..."
            if [[ "$DRY_RUN" == true ]]; then
                log_verbose "[DRY-RUN] sed 's|$esc_old|$esc_new|g' $cfg_file"
            else
                # Portable in-place sed replacement (BSD sed first, then GNU)
                sed -i '' "s|$esc_old|$esc_new|g" "$cfg_file" 2>/dev/null || sed -i "s|$esc_old|$esc_new|g" "$cfg_file"
            fi
        done

        # Rewrite preserved symlinks whose target starts with $OLD_HOME/
        while IFS= read -r link_path; do
            [[ -z "$link_path" ]] && continue
            link_target="$(readlink "$link_path")"
            if [[ "$link_target" == "$OLD_HOME/"* ]]; then
                new_target="${HOME}${link_target#$OLD_HOME}"
                if [[ "$DRY_RUN" == true ]]; then
                    log_verbose "[DRY-RUN] relink ${link_path#$TEMP_DIR/}: $link_target -> $new_target"
                else
                    log_verbose "Relinking ${link_path#$TEMP_DIR/}: $link_target -> $new_target"
                    ln -sfn "$new_target" "$link_path"
                fi
            fi
        done < <(find "$TEMP_DIR" -type l 2>/dev/null)
    else
        log_verbose "Old home directory matches current home. No path updates required."
    fi
else
    log_verbose "No absolute script paths detected in backup."
fi

# Helper to copy directory preserving symlinks (BSD & GNU compatible)
copy_tree() {
    local src="$1"
    local dst="$2"
    mkdir -p "$dst"
    cp -a "$src/." "$dst/"
}

# Install one custom file (gate script or LaunchAgent plist) into a directory outside the
# whole-directory restores above. An identical file is left alone; a different one is saved in
# <dir>.backup/ first (not inside ~/Library/LaunchAgents, which launchd scans); a symlink is skipped.
install_custom_file() {
    local src="$1" dst_dir="$2" mode="$3"
    local dst="$dst_dir/${src:t}"
    mkdir -p "$dst_dir"
    if [[ -L "$dst" ]]; then
        log_warning "Skipping $dst: it is a symlink, not replaced"
        return
    fi
    if [[ -e "$dst" ]]; then
        if cmp -s "$src" "$dst"; then
            chmod "$mode" "$dst"
            log_verbose "Unchanged $dst"
            return
        fi
        mkdir -p "${dst_dir}.backup"
        cp -p "$dst" "${dst_dir}.backup/${dst:t}"
        log_warning "Replacing existing $dst (previous copy saved in ${dst_dir}.backup/)"
    fi
    cp "$src" "$dst"
    chmod "$mode" "$dst"
    log_verbose "Restored $dst"
}

# Safely back up existing configuration directories before replacing
if [[ "$DRY_RUN" == false ]]; then
    if [[ -d "$TEMP_DIR/.claude" && -d "$HOME/.claude" ]]; then
        log_info "Backing up existing ~/.claude to ~/.claude.backup"
        rm -rf "$HOME/.claude.backup"
        cp -a "$HOME/.claude" "$HOME/.claude.backup"
    fi
    if [[ -f "$TEMP_DIR/.claude.json" && -f "$HOME/.claude.json" ]]; then
        log_info "Backing up existing ~/.claude.json to ~/.claude.json.backup"
        cp "$HOME/.claude.json" "$HOME/.claude.json.backup"
    fi
    if [[ -d "$TEMP_DIR/.agents" && -d "$HOME/.agents" ]]; then
        log_info "Backing up existing ~/.agents to ~/.agents.backup"
        rm -rf "$HOME/.agents.backup"
        cp -a "$HOME/.agents" "$HOME/.agents.backup"
    fi
    if [[ -d "$TEMP_DIR/.gemini/antigravity-cli" && -d "$HOME/.gemini/antigravity-cli" ]]; then
        log_info "Backing up existing ~/.gemini/antigravity-cli to ~/.gemini/antigravity-cli.backup"
        rm -rf "$HOME/.gemini/antigravity-cli.backup"
        cp -a "$HOME/.gemini/antigravity-cli" "$HOME/.gemini/antigravity-cli.backup"
    fi
    if [[ -d "$TEMP_DIR/.gemini/config" && -d "$HOME/.gemini/config" ]]; then
        log_info "Backing up existing ~/.gemini/config to ~/.gemini/config.backup"
        rm -rf "$HOME/.gemini/config.backup"
        cp -a "$HOME/.gemini/config" "$HOME/.gemini/config.backup"
    fi
    REX_CONFIG_DST="${XDG_CONFIG_HOME:-$HOME/.config}/rex"
    if [[ -d "$TEMP_DIR/.config/rex" && -d "$REX_CONFIG_DST" ]]; then
        log_info "Backing up existing $REX_CONFIG_DST to ${REX_CONFIG_DST}.backup"
        rm -rf "${REX_CONFIG_DST}.backup"
        cp -a "$REX_CONFIG_DST" "${REX_CONFIG_DST}.backup"
    fi

    # Perform restoration
    log_info "Writing settings to home directory..."
    mkdir -p "$HOME" "$HOME/.gemini"

    if [[ -d "$TEMP_DIR/.claude" ]]; then
        rm -rf "$HOME/.claude"
        cp -a "$TEMP_DIR/.claude" "$HOME/.claude"
        log_verbose "Restored ~/.claude/"
    fi

    if [[ -f "$TEMP_DIR/.claude.json" ]]; then
        cp "$TEMP_DIR/.claude.json" "$HOME/.claude.json"
        log_verbose "Restored ~/.claude.json"
    fi

    if [[ -d "$TEMP_DIR/.agents" ]]; then
        rm -rf "$HOME/.agents"
        cp -a "$TEMP_DIR/.agents" "$HOME/.agents"
        log_verbose "Restored ~/.agents/"
    fi

    if [[ -d "$TEMP_DIR/.gemini/antigravity-cli" ]]; then
        mkdir -p "$HOME/.gemini/antigravity-cli"
        # Overlay settings/bin/customizations without deleting local conversations/brain if present
        copy_tree "$TEMP_DIR/.gemini/antigravity-cli" "$HOME/.gemini/antigravity-cli"
        log_verbose "Restored ~/.gemini/antigravity-cli/ settings"
    fi

    if [[ -d "$TEMP_DIR/.gemini/config" ]]; then
        rm -rf "$HOME/.gemini/config"
        cp -a "$TEMP_DIR/.gemini/config" "$HOME/.gemini/config"
        log_verbose "Restored ~/.gemini/config/"
    fi

    if [[ -f "$TEMP_DIR/.gemini/GEMINI.md" ]]; then
        cp "$TEMP_DIR/.gemini/GEMINI.md" "$HOME/.gemini/GEMINI.md"
        log_verbose "Restored ~/.gemini/GEMINI.md"
    fi

    for sub in agents commands skills; do
        if [[ -d "$TEMP_DIR/.gemini/$sub" ]]; then
            rm -rf "$HOME/.gemini/$sub"
            cp -a "$TEMP_DIR/.gemini/$sub" "$HOME/.gemini/$sub"
            log_verbose "Restored ~/.gemini/$sub/"
        fi
    done

    # Restore skill CLI symlinks into ~/.local/bin without touching other binaries
    if [[ -d "$TEMP_DIR/.local/bin" ]]; then
        mkdir -p "$HOME/.local/bin"
        for bin_entry in "$TEMP_DIR/.local/bin"/*(N); do
            cp -a "$bin_entry" "$HOME/.local/bin/${bin_entry:t}"
            log_verbose "Restored ~/.local/bin/${bin_entry:t}"
        done
    fi

    # Restore custom gate scripts into ~/.local/bin (file by file; the directory holds binaries)
    for custom_file in "$TEMP_DIR/.custom-backup/bin"/*(N.); do
        install_custom_file "$custom_file" "$HOME/.local/bin" 755
    done

    # Restore custom LaunchAgents. They are copied only: loading is left to launchd at the next login
    # or to the launchctl commands printed at the end.
    for custom_file in "$TEMP_DIR/.custom-backup/LaunchAgents"/*.plist(N.); do
        install_custom_file "$custom_file" "$HOME/Library/LaunchAgents" 644
    done

    # Restore Rex config directory (~/.config/rex/)
    if [[ -d "$TEMP_DIR/.config/rex" ]]; then
        mkdir -p "$(dirname "$REX_CONFIG_DST")"
        rm -rf "$REX_CONFIG_DST"
        cp -a "$TEMP_DIR/.config/rex" "$REX_CONFIG_DST"
        find "$REX_CONFIG_DST" -type f \( -name '*.sh' -o -name '*.zsh' -o -name '*.py' \) -exec chmod +x {} + 2>/dev/null || true
        log_verbose "Restored $REX_CONFIG_DST/"
    fi

    # Restore Rex macOS preferences (merged onto existing defaults so machine-local keys are preserved)
    REX_RUNNING=false
    if [[ -f "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" ]]; then
        if [[ "$(uname)" != "Darwin" ]]; then
            log_warning "Skipping Rex macOS preferences import (not running on macOS)"
        else
            if pgrep -x "Rex" >/dev/null 2>&1; then
                REX_RUNNING=true
                log_warning "Rex.app is currently running. Quit and relaunch Rex after restore for all UI preferences to take effect."
            fi

            EXISTING_REX_PLIST="$TEMP_DIR/existing-rex.plist"
            if defaults export com.superlogical.rex "$EXISTING_REX_PLIST" 2>/dev/null && [[ -s "$EXISTING_REX_PLIST" ]]; then
                REX_PREFS_BACKUP="${XDG_CONFIG_HOME:-$HOME/.config}/rex-prefs.backup.plist"
                mkdir -p "$(dirname "$REX_PREFS_BACKUP")"
                cp "$EXISTING_REX_PLIST" "$REX_PREFS_BACKUP"
                log_info "Backed up existing com.superlogical.rex defaults to $REX_PREFS_BACKUP"
            else
                rm -f "$EXISTING_REX_PLIST"
            fi

            MERGED_REX_PLIST="$TEMP_DIR/merged-rex.plist"
            if python3 - "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" "$EXISTING_REX_PLIST" "$MERGED_REX_PLIST" <<'PY'
import os
import plistlib
import sys

src_path, existing_path, merged_path = sys.argv[1], sys.argv[2], sys.argv[3]

merged = {}
if os.path.exists(existing_path) and os.path.getsize(existing_path) > 0:
    try:
        with open(existing_path, "rb") as f:
            merged = plistlib.load(f)
    except Exception:
        merged = {}

with open(src_path, "rb") as f:
    backup_prefs = plistlib.load(f)

merged.update(backup_prefs)

with open(merged_path, "wb") as f:
    plistlib.dump(merged, f, fmt=plistlib.FMT_XML, sort_keys=True)
PY
            then
                if defaults import com.superlogical.rex "$MERGED_REX_PLIST"; then
                    log_verbose "Imported macOS preferences for com.superlogical.rex"
                else
                    log_warning "Failed to import Rex macOS preferences via defaults import"
                fi
            else
                log_warning "Failed to prepare merged Rex preferences plist"
            fi
        fi
    fi

    # Locate rex CLI for optional hosts restore and config validation/reload
    REX_BIN=""
    if command -v rex &>/dev/null; then
        REX_BIN="$(command -v rex)"
    elif [[ -x "$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex" ]]; then
        REX_BIN="$HOME/Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
    fi

    # Restore remote Rex hosts if present
    if [[ -f "$TEMP_DIR/.rex-backup/hosts.json" ]]; then
        if [[ -z "$REX_BIN" ]]; then
            log_warning "rex CLI not found; skipping remote Rex hosts restoration"
        else
            python3 - "$TEMP_DIR/.rex-backup/hosts.json" "$REX_BIN" <<'PY' || log_warning "Some remote Rex hosts could not be restored"
import json
import subprocess
import sys

hosts_path, rex_bin = sys.argv[1], sys.argv[2]

with open(hosts_path, "r", encoding="utf-8") as f:
    data = json.load(f)

hosts = data.get("hosts") or []
if not hosts:
    sys.exit(0)

existing_labels = set()
res = subprocess.run([rex_bin, "hosts", "list", "--json", "--timeout", "2s"], capture_output=True, text=True)
if res.returncode == 0 and res.stdout.strip():
    try:
        cur = json.loads(res.stdout)
        for h in cur.get("hosts") or []:
            if h.get("label"):
                existing_labels.add(h["label"].lower())
    except Exception:
        pass

for h in hosts:
    label = h.get("label") or ""
    endpoints = h.get("endpoints") or ([h["endpoint"]] if h.get("endpoint") else [])
    if not label or not endpoints:
        continue
    if label.lower() in existing_labels:
        print(f"[INFO] Rex host '{label}' already exists, skipping")
        continue
    cmd = [rex_bin, "hosts", "add"]
    if h.get("icon"):
        cmd.extend(["--icon", h["icon"]])
    cmd.append(label)
    cmd.extend(endpoints)
    add_res = subprocess.run(cmd, capture_output=True, text=True)
    if add_res.returncode == 0:
        print(f"[SUCCESS] Added Rex host: {label}")
    else:
        print(f"[WARNING] Failed to add Rex host '{label}': {add_res.stderr.strip()}", file=sys.stderr)
PY
        fi
    fi

    # Validate and reload Rex config if rex CLI is installed
    if [[ -n "$REX_BIN" && -f "$REX_CONFIG_DST/init.lua" ]]; then
        if "$REX_BIN" config check --timeout 2s >/dev/null 2>&1; then
            log_verbose "rex config check passed"
            "$REX_BIN" config reload --timeout 2s >/dev/null 2>&1 || true
        else
            log_warning "rex config check reported an issue; run 'rex config check' to inspect"
        fi
    fi

    # Make scripts executable
    log_verbose "Restoring script executable permissions..."
    if [[ -d "$HOME/.gemini/antigravity-cli/bin" ]]; then
        chmod +x "$HOME"/.gemini/antigravity-cli/bin/* 2>/dev/null || true
    fi
    if [[ -d "$HOME/.claude" ]]; then
        chmod +x "$HOME"/.claude/statusline-*.sh 2>/dev/null || true
    fi
    if [[ -d "$HOME/.agents/skills" ]]; then
        find "$HOME/.agents/skills" -type f \( -name '*.sh' -o -name '*.py' -o -name '*.zsh' \) -exec chmod +x {} + 2>/dev/null || true
    fi

    log_success "Settings restored successfully!"
    custom_plists=("$TEMP_DIR/.custom-backup/LaunchAgents"/*.plist(N.))
    if [[ ${#custom_plists[@]} -gt 0 ]]; then
        log_info "LaunchAgents were copied to ~/Library/LaunchAgents but not loaded."
        log_info "They also need their own files and repos (e.g. ~/dev projects, TLS and htpasswd files) to be in place."
        log_info "To load one now (launchd also loads them at the next login):"
        for custom_file in "${custom_plists[@]}"; do
            echo "  launchctl bootstrap gui/\$(id -u) ~/Library/LaunchAgents/${custom_file:t}"
        done
    fi
    if [[ "$REX_RUNNING" == true ]]; then
        log_info "Quit and relaunch Rex.app so restored UI preferences take effect."
    fi
    if [[ -d "$TEMP_DIR/.config/rex" || -f "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" ]]; then
        log_info "On a new machine, also run 'rex skill setup' after installing Rex to register its agent skill/hooks."
    fi
else
    log_info "[DRY-RUN] The following configurations would be restored to ~:"
    [[ -d "$TEMP_DIR/.claude" ]] && echo "  - ~/.claude/"
    [[ -f "$TEMP_DIR/.claude.json" ]] && echo "  - ~/.claude.json"
    [[ -d "$TEMP_DIR/.agents" ]] && echo "  - ~/.agents/ (shared global skills)"
    [[ -d "$TEMP_DIR/.gemini/antigravity-cli" ]] && echo "  - ~/.gemini/antigravity-cli/"
    [[ -d "$TEMP_DIR/.gemini/config" ]] && echo "  - ~/.gemini/config/ (Antigravity global skills, plugins, rules, mcp_config.json)"
    [[ -f "$TEMP_DIR/.gemini/GEMINI.md" ]] && echo "  - ~/.gemini/GEMINI.md"
    [[ -d "$TEMP_DIR/.gemini/agents" ]] && echo "  - ~/.gemini/agents/"
    [[ -d "$TEMP_DIR/.gemini/commands" ]] && echo "  - ~/.gemini/commands/"
    [[ -d "$TEMP_DIR/.gemini/skills" ]] && echo "  - ~/.gemini/skills/"
    [[ -d "$TEMP_DIR/.local/bin" ]] && echo "  - ~/.local/bin/ (skill CLI symlinks: $(ls "$TEMP_DIR/.local/bin" | tr '\n' ' '))"
    [[ -d "$TEMP_DIR/.custom-backup/bin" ]] && echo "  - ~/.local/bin/ (gate scripts: $(ls "$TEMP_DIR/.custom-backup/bin" | tr '\n' ' '))"
    [[ -d "$TEMP_DIR/.custom-backup/LaunchAgents" ]] && echo "  - ~/Library/LaunchAgents/ (copied, not loaded: $(ls "$TEMP_DIR/.custom-backup/LaunchAgents" | tr '\n' ' '))"
    [[ -d "$TEMP_DIR/.config/rex" ]] && echo "  - ~/.config/rex/ (Rex config & scripts: $(ls "$TEMP_DIR/.config/rex" | tr '\n' ' '))"
    [[ -f "$TEMP_DIR/.rex-backup/com.superlogical.rex.plist" ]] && echo "  - com.superlogical.rex macOS preferences (merged via defaults import)"
    [[ -f "$TEMP_DIR/.rex-backup/hosts.json" ]] && echo "  - Remote Rex hosts (via rex hosts add)"
    log_success "[DRY-RUN] Dry run completed. No files were modified."
fi

exit 0
