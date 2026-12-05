#!/usr/bin/env zsh

# setup-app-launcher.zsh
# Clones the app launcher (private repo) into ~/dev/tools/app-launcher and adds the
# `apps` alias to ~/.zshrc. Safe to re-run.

set -euo pipefail

log_info() {
    echo "[INFO] $*"
}

log_error() {
    echo "[ERROR] $*" >&2
}

SCRIPT_NAME="$(basename "$0")"
APP_LAUNCHER_REPO="${APP_LAUNCHER_REPO:-https://github.com/guyguy2/app-launcher.git}"
DEST="$HOME/dev/tools/app-launcher"
ZSHRC="$HOME/.zshrc"
ALIAS_LINE="alias apps='python3 ~/dev/tools/app-launcher/tui.py'"
DRY_RUN=false

show_help() {
    cat << HELP
Usage: ${SCRIPT_NAME} [OPTIONS]

Clones the app launcher into ~/dev/tools/app-launcher and adds the \`apps\` alias
to ~/.zshrc. Safe to re-run: an existing clone or \`apps\` alias is left as is.

The repo is private, so sign in first:  gh auth login

Run this after install-homebrew-new-mac.zsh, which replaces ~/.zshrc.

Options:
  --dry-run    Preview actions without cloning or modifying files
  -h, --help   Show this help message

Exit codes:
  0 - Success
  1 - General / invalid argument error
  2 - Missing dependency (git)
  3 - Git clone failed
HELP
}

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

if ! command -v git >/dev/null 2>&1; then
    log_error "git is required but not installed"
    exit 2
fi

if [[ -d "$DEST/.git" ]]; then
    log_info "App launcher already cloned at $DEST (skipping)"
elif [[ -e "$DEST" ]]; then
    log_error "$DEST exists and is not a git repository; move or remove it first"
    exit 1
elif [[ "$DRY_RUN" == true ]]; then
    log_info "[dry-run] git clone $APP_LAUNCHER_REPO $DEST"
else
    log_info "Cloning app launcher into $DEST..."
    mkdir -p "${DEST:h}"
    if ! git clone "$APP_LAUNCHER_REPO" "$DEST"; then
        log_error "Clone failed. The repo is private: run 'gh auth login', then 'gh auth setup-git', and retry"
        exit 3
    fi
fi

if [[ -f "$ZSHRC" ]] && grep -q '^[[:space:]]*alias apps=' "$ZSHRC"; then
    log_info "An apps alias is already in $ZSHRC (leaving it as is)"
elif [[ "$DRY_RUN" == true ]]; then
    log_info "[dry-run] Append to $ZSHRC: $ALIAS_LINE"
else
    # Start on a new line if the file does not end with one
    if [[ -s "$ZSHRC" && -n "$(tail -c 1 "$ZSHRC")" ]]; then
        echo >> "$ZSHRC"
    fi
    echo "$ALIAS_LINE" >> "$ZSHRC"
    log_info "Added the apps alias to $ZSHRC (open a new terminal to use it)"
fi
