#!/usr/bin/env zsh

# push-mac-backup.zsh
# Copies a backup made by backup-dev-environment.zsh into a clone of the private
# mac-backup repo as plain files, then commits and pushes. Nothing is pushed unless
# gitleaks is installed and finds nothing.

set -euo pipefail

log_info() {
    echo "[INFO] $*"
}

log_error() {
    echo "[ERROR] $*" >&2
}

log_warning() {
    echo "[WARNING] $*" >&2
}

SCRIPT_NAME="$(basename "$0")"
REPO="${MAC_BACKUP_DIR:-$HOME/dev/automation/mac-backup}"
SETTINGS_ZIP=""
DOTFILES_DIR=""

show_help() {
    cat << HELP
Usage: ${SCRIPT_NAME} [--settings ZIP] [--dotfiles DIR]

Copies a backup into the mac-backup clone, commits and pushes it.
backup-dev-environment.zsh runs this for you.

  --settings ZIP   AI settings zip from backup-ai-settings.zsh
  --dotfiles DIR   dotfiles folder from backup-dev-environment.zsh
  -h, --help       Show this help message

Clone: ~/dev/automation/mac-backup (override with MAC_BACKUP_DIR). It must contain
a .mac-backup file, so the backup is never written into some other repo.

Left out: downloaded plugins and synced skills (their names go to plugins.txt),
conversation history, and credential files. From ~/.gemini only named files are kept.

Exit codes:
  0 - Pushed, nothing to push, or no clone (skipped)
  1 - General / argument error
  4 - Not pushed (possible secret, gitleaks missing, or git push failed)
HELP
}

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        --settings|--dotfiles)
            if [[ $# -lt 2 ]]; then
                log_error "$1 requires a path"
                exit 1
            fi
            if [[ "$1" == --settings ]]; then SETTINGS_ZIP="$2"; else DOTFILES_DIR="$2"; fi
            shift 2
            ;;
        *)
            log_error "Unknown option: $1"
            exit 1
            ;;
    esac
done

if [[ ! -d "$REPO/.git" ]]; then
    log_warning "No mac-backup clone at $REPO; not pushing. To enable: gh repo clone guyguy2/mac-backup $REPO"
    exit 0
fi
if [[ ! -f "$REPO/.mac-backup" ]]; then
    log_error "$REPO has no .mac-backup file; refusing to write a backup into it"
    exit 1
fi

if git -C "$REPO" rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1; then
    git -C "$REPO" pull -q --ff-only || log_warning "Could not pull $REPO; continuing"
fi

STAGE=$(mktemp -d)
UNPACKED=$(mktemp -d)
trap "rm -rf '$STAGE' '$UNPACKED'" EXIT

# Never copied, wherever they appear
NEVER=(
    --exclude='.git/' --exclude='__pycache__/' --exclude='*.pyc' --exclude='.DS_Store'
    --exclude='settings.local.json' --exclude='.env' --exclude='.env.*'
    --exclude='*.pem' --exclude='*.key' --exclude='id_rsa*' --exclude='id_ed25519*'
    --exclude='oauth_creds.json' --exclude='auth.json' --exclude='.credentials.json'
)

if [[ -n "$SETTINGS_ZIP" ]]; then
    unzip -q "$SETTINGS_ZIP" -d "$UNPACKED"
    mkdir "$STAGE/ai-settings"
    # Downloaded content that can be fetched again
    rsync -a "${NEVER[@]}" \
        --exclude='/.claude/plugins/marketplaces/' \
        --exclude='/.claude/plugins/synced/' \
        --exclude='/.claude/plugins/plugin-catalog-cache.json' \
        --exclude='/.claude/plugins/plugin-directory-cache-v2.json' \
        --exclude='/.claude/skills/synced/' \
        --exclude='/.gemini/config/plugins/' \
        --exclude='/.gemini/antigravity-cli/plugins/' \
        "$UNPACKED/" "$STAGE/ai-settings/"
    {
        for p in "$UNPACKED"/.claude/plugins/marketplaces/*(N/); do echo "claude-marketplace ${p:t}"; done
        for p in "$UNPACKED"/.gemini/config/plugins/*(N/); do echo "gemini-plugin ${p:t}"; done
        for p in "$UNPACKED"/.gemini/antigravity-cli/plugins/*(N/); do echo "antigravity-cli-plugin ${p:t}"; done
    } > "$STAGE/plugins.txt"
fi

if [[ -n "$DOTFILES_DIR" ]]; then
    mkdir "$STAGE/dotfiles"
    # Allowlist: ~/.gemini also holds credentials and conversation history
    for f in .zshrc .gitconfig .ssh-config .geminirc homebrew-packages.txt \
        .gemini/settings.json .gemini/AGENTS.md .gemini/trustedFolders.json .gemini/projects.json; do
        [[ -f "$DOTFILES_DIR/$f" ]] || continue
        mkdir -p "$STAGE/dotfiles/${f:h}"
        cp -L "$DOTFILES_DIR/$f" "$STAGE/dotfiles/$f"
    done
fi

if command -v gitleaks >/dev/null 2>&1; then
    HAVE_GITLEAKS=true
    if ! (cd "$STAGE" && gitleaks dir . --redact --no-banner --log-level warn --verbose --gitleaks-ignore-path "$REPO"); then
        log_error "gitleaks found a possible secret; nothing was written to $REPO"
        log_error "Remove it, or add its Fingerprint to $REPO/.gitleaksignore if it is a false positive"
        exit 4
    fi
else
    HAVE_GITLEAKS=false
fi

PATHS=()
for dir in ai-settings dotfiles; do
    [[ -d "$STAGE/$dir" ]] || continue
    mkdir -p "$REPO/$dir"
    rsync -a --checksum --delete "$STAGE/$dir/" "$REPO/$dir/"
    PATHS+=("$dir")
done
if [[ -f "$STAGE/plugins.txt" ]]; then
    cp "$STAGE/plugins.txt" "$REPO/plugins.txt"
    PATHS+=(plugins.txt)
fi

if [[ ${#PATHS[@]} -eq 0 ]]; then
    log_info "Nothing to copy"
    exit 0
fi

# -f: a .gitignore inside a backed-up skill must not drop files from the backup
git -C "$REPO" add -A -f -- "${PATHS[@]}"
if git -C "$REPO" diff --cached --quiet; then
    log_info "No changes since the last backup"
else
    git -C "$REPO" commit -q -m "backup: $(date +%Y-%m-%d) $(hostname -s)"
fi

if [[ "$HAVE_GITLEAKS" == false ]]; then
    log_error "Committed in $REPO but NOT pushed: gitleaks is not installed (brew install gitleaks), then re-run"
    exit 4
fi
# Scan the history too: it may hold commits made while gitleaks was missing
if ! gitleaks git --redact --no-banner --log-level warn "$REPO"; then
    log_error "gitleaks found a possible secret in the history of $REPO; not pushed"
    exit 4
fi
if ! git -C "$REPO" push -q -u origin HEAD; then
    log_error "git push failed; the commit is kept in $REPO"
    exit 4
fi
log_info "Backup is up to date on GitHub"
