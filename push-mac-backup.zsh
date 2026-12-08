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
FORCE_SHRINK=false
# Shrink guard: refuse when the new backup has under half of the files already committed,
# but only once the commit holds at least this many files
SHRINK_MIN_COMMITTED=20

show_help() {
    cat << HELP
Usage: ${SCRIPT_NAME} [--settings ZIP] [--dotfiles DIR] [--force-shrink]

Copies a backup into the mac-backup clone, commits and pushes it.
backup-dev-environment.zsh runs this for you.

  --settings ZIP   AI settings zip from backup-ai-settings.zsh
  --dotfiles DIR   dotfiles folder from backup-dev-environment.zsh
  --force-shrink   Push even if the backup has far fewer files than the last commit
  -h, --help       Show this help message

Shrink guard: the backup replaces what the clone holds (files no longer present are deleted).
If the new backup has fewer than half of the files committed in HEAD under the same folders
(ai-settings, dotfiles), and HEAD holds at least ${SHRINK_MIN_COMMITTED}, it is refused before the clone is
touched. This catches a backup run on a fresh Mac before its settings were restored.

Clone: ~/dev/automation/mac-backup (override with MAC_BACKUP_DIR). It must contain
a .mac-backup file, so the backup is never written into some other repo.

Left out: downloaded plugins and synced skills (their names go to plugins.txt),
conversation history, and credential files. From ~/.gemini only named files are kept.

Exit codes:
  0 - Pushed, nothing to push, or no clone (skipped)
  1 - General / argument error
  4 - Not pushed (possible secret, gitleaks missing, or git push failed)
  5 - Refused by the shrink guard; nothing was written, committed or pushed
HELP
}

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        --force-shrink)
            FORCE_SHRINK=true
            shift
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
    for f in .zshrc .gitconfig .ssh-config .geminirc Brewfile.dump \
        .gemini/settings.json .gemini/AGENTS.md .gemini/trustedFolders.json .gemini/projects.json; do
        [[ -f "$DOTFILES_DIR/$f" ]] || continue
        mkdir -p "$STAGE/dotfiles/${f:h}"
        cp -L "$DOTFILES_DIR/$f" "$STAGE/dotfiles/$f"
    done
fi

# Shrink guard. Runs before gitleaks and before anything in the clone is touched, because the
# rsync below deletes. It compares only the folders this run replaces (a run with just dotfiles
# must not be measured against the committed ai-settings), counting files and symlinks on both sides.
if [[ "$FORCE_SHRINK" == false ]] && git -C "$REPO" rev-parse --verify -q HEAD >/dev/null 2>&1; then
    SYNC_DIRS=()
    for dir in ai-settings dotfiles; do
        [[ -d "$STAGE/$dir" ]] && SYNC_DIRS+=("$dir")
    done
    if [[ ${#SYNC_DIRS[@]} -gt 0 ]]; then
        COMMITTED=$(git -C "$REPO" ls-tree -r --name-only HEAD -- "${SYNC_DIRS[@]}" | wc -l | tr -d ' ')
        NEW_COUNT=0
        for dir in "${SYNC_DIRS[@]}"; do
            NEW_COUNT=$(( NEW_COUNT + $(find "$STAGE/$dir" ! -type d | wc -l | tr -d ' ') ))
        done
        if [[ $COMMITTED -ge $SHRINK_MIN_COMMITTED && $(( NEW_COUNT * 2 )) -lt $COMMITTED ]]; then
            RERUN="$SCRIPT_NAME --force-shrink"
            [[ -n "$SETTINGS_ZIP" ]] && RERUN+=" --settings $SETTINGS_ZIP"
            [[ -n "$DOTFILES_DIR" ]] && RERUN+=" --dotfiles $DOTFILES_DIR"
            log_error "Refusing to push: the new backup has $NEW_COUNT files in ${SYNC_DIRS[*]}, but the last commit in $REPO has $COMMITTED (under half)."
            log_error "This looks like a backup of a fresh or half-restored Mac. Restore first: ./restore-ai-settings.zsh $REPO/ai-settings"
            log_error "If the drop is intended, run: $RERUN"
            exit 5
        fi
    fi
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
