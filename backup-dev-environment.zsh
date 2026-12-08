#!/usr/bin/env zsh

# backup-dev-environment.zsh
# Orchestrates backup of development environment settings including AI CLI settings and dotfiles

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

Orchestrates comprehensive backup of development environment settings including:
  - Claude, Antigravity (CLI + ~/.gemini/config), shared ~/.agents skills, and Rex terminal settings (via backup-ai-settings.zsh)
  - Shell configuration (.zshrc)
  - Git configuration (.gitconfig)
  - SSH configuration (.ssh/config)
  - Remaining Gemini CLI settings (.gemini, .geminirc)
  - Homebrew installed packages list (formulae and casks)

Creates a timestamped zip for AI & Rex settings and a plain directory for dotfiles in data/.

Options:
  -v, --verbose         Verbose output (passed to backup-ai-settings.zsh)
  -h, --help            Show this help message
  --skip-settings       Skip Claude, Antigravity & Rex settings backup
  --skip-claude         Alias for --skip-settings
  --skip-dotfiles       Skip dotfiles backup
  --no-push             Keep the backup local; do not push to the mac-backup repo

Examples:
  ${SCRIPT_NAME}                              # Create timestamped backups
  ${SCRIPT_NAME} --verbose                    # Show detailed output
  ${SCRIPT_NAME} --skip-dotfiles              # Only backup settings

Directory structure:
  data/
    ├── ai-settings-20260703-120000.zip        # Claude, Antigravity, ~/.agents & Rex settings backup
    └── dotfiles-20260703-120000/              # Dotfiles (.zshrc, .gitconfig, .ssh-config, .gemini/, Brewfile.dump)

If ~/dev/automation/mac-backup is cloned, the backup is also committed and pushed
there as plain files (see push-mac-backup.zsh).

Restoring from backup:
  1. Restore AI & Rex settings (rewrites paths, preserves symlinks, imports Rex preferences):
     ./restore-ai-settings.zsh data/ai-settings-*.zip

  2. Restore dotfiles:
     cp data/dotfiles-*/.zshrc ~
     cp data/dotfiles-*/.gitconfig ~
     cp data/dotfiles-*/.ssh-config ~/.ssh/config  # if present

  3. Restart terminal and CLI tools

Exit codes:
  0 - Success
  1 - General error
  2 - Missing required files
  3 - Backup creation failed
  4 - Local backup made, but not pushed to mac-backup

EOF
}

# Parse command-line arguments
VERBOSE=false
VERBOSE_FLAG=""
SKIP_SETTINGS=false
SKIP_DOTFILES=false
NO_PUSH=false

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        -v|--verbose)
            VERBOSE=true
            VERBOSE_FLAG="--verbose"
            shift
            ;;
        --skip-settings|--skip-claude)
            SKIP_SETTINGS=true
            shift
            ;;
        --no-push)
            NO_PUSH=true
            shift
            ;;
        --skip-dotfiles)
            SKIP_DOTFILES=true
            shift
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

# Get script directory (where backup-ai-settings.zsh should be)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS_BACKUP_SCRIPT="$SCRIPT_DIR/backup-ai-settings.zsh"

# Verify backup-ai-settings.zsh exists
if [[ "$SKIP_SETTINGS" == false ]] && [[ ! -f "$SETTINGS_BACKUP_SCRIPT" ]]; then
    log_error "Cannot find backup-ai-settings.zsh in $SCRIPT_DIR"
    log_error "Please ensure backup-ai-settings.zsh is in the same directory as this script"
    exit 2
fi

# Use data/ directory next to this script
DATA_DIR="$SCRIPT_DIR/data"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)

log_info "Creating development environment backup..."
log_verbose "Output directory: $DATA_DIR"

# Create data directory
if ! mkdir -p "$DATA_DIR"; then
    log_error "Failed to create data directory: $DATA_DIR"
    exit 3
fi

# Track what was backed up
BACKED_UP_FILES=()

# Backup settings
if [[ "$SKIP_SETTINGS" == false ]]; then
    SETTINGS_ZIP_NAME="ai-settings-${TIMESTAMP}.zip"

    if "$SETTINGS_BACKUP_SCRIPT" -o "$DATA_DIR/$SETTINGS_ZIP_NAME" $VERBOSE_FLAG; then
        log_verbose "Settings backed up to data/$SETTINGS_ZIP_NAME"
        BACKED_UP_FILES+=("$SETTINGS_ZIP_NAME")
    else
        log_error "Failed to backup settings"
        exit 3
    fi
else
    log_verbose "Skipping settings backup"
fi

# Backup dotfiles
if [[ "$SKIP_DOTFILES" == false ]]; then
    log_info "Backing up dotfiles..."

    # Create dotfiles output directory directly in data/
    DOTFILES_DIR="$DATA_DIR/dotfiles-${TIMESTAMP}"
    mkdir -p "$DOTFILES_DIR"
    DOTFILES_COLLECTED=false

    # Backup .zshrc
    if [[ -f "$HOME/.zshrc" ]]; then
        log_verbose "Copying .zshrc"
        if cp "$HOME/.zshrc" "$DOTFILES_DIR/.zshrc"; then
            DOTFILES_COLLECTED=true
        else
            log_warning "Failed to copy .zshrc"
        fi
    else
        log_verbose ".zshrc not found, skipping"
    fi

    # Backup .gitconfig
    if [[ -f "$HOME/.gitconfig" ]]; then
        log_verbose "Copying .gitconfig"
        if cp "$HOME/.gitconfig" "$DOTFILES_DIR/.gitconfig"; then
            DOTFILES_COLLECTED=true
        else
            log_warning "Failed to copy .gitconfig"
        fi
    else
        log_verbose ".gitconfig not found, skipping"
    fi

    # Backup .ssh/config
    if [[ -f "$HOME/.ssh/config" ]]; then
        log_verbose "Copying .ssh/config"
        if cp "$HOME/.ssh/config" "$DOTFILES_DIR/.ssh-config"; then
            DOTFILES_COLLECTED=true
        else
            log_warning "Failed to copy .ssh/config"
        fi
    else
        log_verbose ".ssh/config not found, skipping"
    fi

    # Backup .gemini directory (excluding sensitive auth files, session data, and the antigravity-cli settings directory backed up separately)
    if [[ -d "$HOME/.gemini" ]]; then
        log_verbose "Copying .gemini directory (excluding sensitive files and antigravity-cli)"
        mkdir -p "$DOTFILES_DIR/.gemini"
        if rsync -a \
            --exclude='oauth_creds.json' \
            --exclude='google_accounts.json' \
            --exclude='google_account_id' \
            --exclude='user_id' \
            --exclude='installation_id' \
            --exclude='tmp/' \
            --exclude='sandbox/' \
            --exclude='antigravity/implicit/' \
            --exclude='antigravity/installation_id' \
            --exclude='antigravity/code_tracker/' \
            --exclude='antigravity-backup/' \
            --exclude='antigravity-cli/' \
            --exclude='config/' \
            "$HOME/.gemini/" "$DOTFILES_DIR/.gemini/"; then
            DOTFILES_COLLECTED=true
        else
            log_warning "Failed to copy .gemini directory"
        fi
    else
        log_verbose ".gemini directory not found, skipping"
    fi

    # Backup .geminirc file (alternative Gemini CLI config)
    if [[ -f "$HOME/.geminirc" ]]; then
        log_verbose "Copying .geminirc"
        if cp "$HOME/.geminirc" "$DOTFILES_DIR/.geminirc"; then
            DOTFILES_COLLECTED=true
        else
            log_warning "Failed to copy .geminirc"
        fi
    else
        log_verbose ".geminirc not found, skipping"
    fi

    # Capture what is installed as a Brewfile, to compare with the repo's Brewfile:
    #   brew bundle dump --file=- | diff - Brewfile
    if command -v brew &>/dev/null; then
        log_verbose "Capturing Homebrew packages as a Brewfile"
        if brew bundle dump --file="$DOTFILES_DIR/Brewfile.dump" --force &>/dev/null; then
            DOTFILES_COLLECTED=true
            log_verbose "Brewfile.dump saved"
        else
            log_warning "brew bundle dump failed, skipping the package list"
        fi
    else
        log_verbose "Homebrew not found, skipping package list"
    fi

    if [[ "$DOTFILES_COLLECTED" == true ]]; then
        log_verbose "Dotfiles backed up to data/dotfiles-${TIMESTAMP}/"
        BACKED_UP_FILES+=("dotfiles-${TIMESTAMP}/")
    else
        log_warning "No dotfiles found to backup"
        rm -rf "$DOTFILES_DIR"
    fi
else
    log_verbose "Skipping dotfiles backup"
fi

# Verify at least something was backed up
if [[ ${#BACKED_UP_FILES[@]} -eq 0 ]]; then
    log_error "No files were backed up"
    # Remove data/ only if this run left it empty; it also holds earlier backups
    rmdir "$DATA_DIR" 2>/dev/null || true
    exit 2
fi

# Clean up old backups (keep only 1 most recent of each type)
log_verbose "Cleaning up old backups in $DATA_DIR"

# Clean up old settings backup files (keep 1 most recent)
OLD_SETTINGS_BACKUPS=("$DATA_DIR"/(ai|claude)-settings-*.zip(N.om[2,-1]))
if [[ ${#OLD_SETTINGS_BACKUPS[@]} -gt 0 ]]; then
    log_verbose "Removing ${#OLD_SETTINGS_BACKUPS[@]} old settings backup(s)"
    for old_backup in "${OLD_SETTINGS_BACKUPS[@]}"; do
        log_verbose "Deleting: $(basename "$old_backup")"
        rm -f "$old_backup"
    done
fi

# Clean up old dotfiles-* directories (keep 1 most recent)
OLD_DOTFILES_BACKUPS=("$DATA_DIR"/dotfiles-*(N/om[2,-1]))
if [[ ${#OLD_DOTFILES_BACKUPS[@]} -gt 0 ]]; then
    log_verbose "Removing ${#OLD_DOTFILES_BACKUPS[@]} old dotfiles backup(s)"
    for old_backup in "${OLD_DOTFILES_BACKUPS[@]}"; do
        log_verbose "Deleting: $(basename "$old_backup")"
        rm -rf "$old_backup"
    done
fi

# Get directory size for display
DIR_SIZE=$(du -sh "$DATA_DIR" | cut -f1)

log_success "Development environment backup completed successfully"
log_info "Output directory: data/ ($DIR_SIZE)"
log_info "Items backed up: ${#BACKED_UP_FILES[@]}"

# Show contents if verbose
if [[ "$VERBOSE" == true ]]; then
    log_verbose "Backup contents:"
    ls -lha "$DATA_DIR"
fi

# Push what was just backed up to the private mac-backup repo
PUSH_SCRIPT="$SCRIPT_DIR/push-mac-backup.zsh"
if [[ "$NO_PUSH" == false && -x "$PUSH_SCRIPT" ]]; then
    PUSH_ARGS=()
    [[ "$SKIP_SETTINGS" == false ]] && PUSH_ARGS+=(--settings "$DATA_DIR/$SETTINGS_ZIP_NAME")
    [[ "$SKIP_DOTFILES" == false && -d "$DOTFILES_DIR" ]] && PUSH_ARGS+=(--dotfiles "$DOTFILES_DIR")
    "$PUSH_SCRIPT" "${PUSH_ARGS[@]}" || exit 4
fi

exit 0
